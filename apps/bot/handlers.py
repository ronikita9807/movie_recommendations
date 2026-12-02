"""Telegram handlers: thin glue between updates, the API client and rendering."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from aiogram import BaseMiddleware, Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandStart, ExceptionTypeFilter
from aiogram.types import (
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardMarkup,
    Message,
    TelegramObject,
    User,
)

from apps.bot import keyboards, texts
from apps.bot.api_client import ApiError, MoviesApiClient, NoAccessError, NotFoundError
from apps.bot.importing import build_import_router
from apps.bot.keyboards import (
    LIST_PAGE_SIZE,
    SEARCH_PAGE_SIZE,
    AskRatingCb,
    ListCb,
    ModeCb,
    MoreCb,
    OpenMovieCb,
    RateCb,
    RefreshMovieCb,
    RemoveCb,
    StatusCb,
    UndoRemoveCb,
)
from apps.bot.memory import BotMemory, LastSearch
from apps.bot.messages import callback_message, edit
from apps.bot.texts import SearchMode
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.watchlists.core.domain.watchlist_entry import WatchStatus

logger = logging.getLogger(__name__)

# The API caps description search at 50 results.
MAX_SEARCH_RESULTS = 50

Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class AuthMiddleware(BaseMiddleware):
    """Resolve our user for every update; stop updates from users without access.

    Puts `user_id` into the handler data.
    """

    def __init__(
        self, api: MoviesApiClient, memory: BotMemory, admin_contact: str
    ) -> None:
        self._api = api
        self._memory = memory
        self._admin_contact = admin_contact

    # Any: aiogram's middleware contract (handler data and result are untyped).
    async def __call__(
        self, handler: Handler, event: TelegramObject, data: dict[str, Any]
    ) -> Any:
        telegram_user: User | None = data.get("event_from_user")
        if telegram_user is None:
            return None
        user_id = self._memory.users.get(telegram_user.id)
        if user_id is None:
            try:
                login = await self._api.login(
                    telegram_user.id, telegram_user.username, telegram_user.first_name
                )
            except NoAccessError:
                await _reply(event, texts.no_access(self._admin_contact))
                return None
            user_id = self._memory.users[telegram_user.id] = login.user_id
        data["user_id"] = user_id
        return await handler(event, data)


async def _reply(event: TelegramObject, text: str) -> None:
    if isinstance(event, Message):
        await event.answer(text)
    elif isinstance(event, CallbackQuery):
        await event.answer(text, show_alert=True)


def build_router(api: MoviesApiClient, memory: BotMemory, admin_contact: str) -> Router:
    """Everything for users with access: login runs once for all child routers.

    Import goes first: while a list is awaited, the text is the list, not a
    search query (the catch-all search handler is in the main router)."""
    root = Router(name="bot")
    auth = AuthMiddleware(api, memory, admin_contact)
    root.message.outer_middleware(auth)
    root.callback_query.outer_middleware(auth)
    root.include_routers(
        build_import_router(api, memory), _build_main_router(api, memory)
    )
    return root


def _build_main_router(api: MoviesApiClient, memory: BotMemory) -> Router:
    router = Router(name="main")

    # --- commands and menu -------------------------------------------------

    @router.message(CommandStart())
    async def start(message: Message, event_from_user: User) -> None:
        memory.awaiting_import.discard(event_from_user.id)
        name = message.from_user.first_name if message.from_user else ""
        await message.answer(texts.welcome(name), reply_markup=keyboards.main_menu())

    @router.message(Command("help"))
    async def help_(message: Message) -> None:
        await message.answer(texts.HELP, reply_markup=keyboards.main_menu())

    @router.message(F.text == texts.BUTTON_BY_NAME)
    async def mode_by_name(message: Message, event_from_user: User) -> None:
        memory.awaiting_import.discard(event_from_user.id)
        memory.modes[event_from_user.id] = SearchMode.NAME
        await message.answer(texts.ASK_NAME)

    @router.message(F.text == texts.BUTTON_BY_DESCRIPTION)
    async def mode_by_description(message: Message, event_from_user: User) -> None:
        memory.awaiting_import.discard(event_from_user.id)
        memory.modes[event_from_user.id] = SearchMode.DESCRIPTION
        await message.answer(texts.ASK_DESCRIPTION)

    @router.message(Command("list"))
    @router.message(F.text == texts.BUTTON_MY_LIST)
    async def my_list(message: Message, user_id: UUID) -> None:
        page = await api.list_watchlist(user_id, None, LIST_PAGE_SIZE, 0)
        await message.answer(
            texts.watchlist_page(page, 0, None),
            reply_markup=keyboards.watchlist(page, None, 0),
        )

    # --- search ------------------------------------------------------------

    async def search_page(
        mode: SearchMode, query: str, page: int
    ) -> tuple[list[MovieDTO], bool]:
        limit = min((page + 1) * SEARCH_PAGE_SIZE, MAX_SEARCH_RESULTS)
        if mode is SearchMode.NAME:
            found = await api.search_by_name(query, limit)
        else:
            found = await api.search_by_description(query, limit)
        start = page * SEARCH_PAGE_SIZE
        has_more = len(found) == limit and limit < MAX_SEARCH_RESULTS
        return found[start : start + SEARCH_PAGE_SIZE], has_more

    async def show_search(
        target: Message, telegram_id: int, mode: SearchMode, query: str, page: int
    ) -> None:
        movies, has_more = await search_page(mode, query, page)
        if not movies:
            text = texts.NOTHING_FOUND[mode] if page == 0 else texts.NO_MORE_RESULTS
            await edit(target, text, None)
            return
        memory.last_searches[telegram_id] = LastSearch(mode=mode, query=query)
        first = page * SEARCH_PAGE_SIZE + 1
        await edit(
            target,
            texts.search_results(movies, first),
            keyboards.search_results(movies, first, page + 1 if has_more else None),
        )

    async def start_search(
        message: Message, bot: Bot, telegram_id: int, mode: SearchMode, query: str
    ) -> None:
        # The first search after a deploy loads the model (seconds).
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        placeholder = await message.answer(texts.SEARCHING)
        await show_search(placeholder, telegram_id, mode, query, page=0)

    @router.message(F.text)
    async def query(message: Message, bot: Bot, event_from_user: User) -> None:
        text = (message.text or "").strip()
        if not text:
            return
        mode = memory.modes.get(event_from_user.id)
        if mode is None:
            memory.pending_queries[event_from_user.id] = text
            await message.answer(
                texts.CHOOSE_MODE, reply_markup=keyboards.mode_choice()
            )
            return
        await start_search(message, bot, event_from_user.id, mode, text)

    @router.callback_query(ModeCb.filter())
    async def choose_mode(
        callback: CallbackQuery,
        callback_data: ModeCb,
        bot: Bot,
        event_from_user: User,
    ) -> None:
        await callback.answer()
        memory.modes[event_from_user.id] = callback_data.mode
        pending = memory.pending_queries.pop(event_from_user.id, None)
        message = callback_message(callback)
        if message is None:
            return
        if pending is None:
            ask = (
                texts.ASK_NAME
                if callback_data.mode is SearchMode.NAME
                else texts.ASK_DESCRIPTION
            )
            await edit(message, ask, None)
            return
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        await edit(message, texts.SEARCHING, None)
        await show_search(
            message, event_from_user.id, callback_data.mode, pending, page=0
        )

    @router.callback_query(MoreCb.filter())
    async def more(
        callback: CallbackQuery, callback_data: MoreCb, event_from_user: User
    ) -> None:
        await callback.answer()
        last = memory.last_searches.get(event_from_user.id)
        message = callback_message(callback)
        if last is None or message is None:
            await callback.answer(texts.OUTDATED, show_alert=True)
            return
        await show_search(
            message, event_from_user.id, last.mode, last.query, callback_data.page
        )

    # --- movie card --------------------------------------------------------

    async def render_card(
        user_id: UUID, movie_id: UUID
    ) -> tuple[str, InlineKeyboardMarkup] | None:
        try:
            movie = await api.get_movie(movie_id)
        except NotFoundError:
            return None
        item = await api.get_watchlist_item(user_id, movie_id)
        return texts.movie_card(movie, item), keyboards.movie_card(movie_id, item)

    async def redraw_card(
        callback: CallbackQuery, user_id: UUID, movie_id: UUID
    ) -> None:
        card = await render_card(user_id, movie_id)
        message = callback_message(callback)
        if card is None or message is None:
            await callback.answer(texts.OUTDATED, show_alert=True)
            return
        await callback.answer()
        await edit(message, *card)

    @router.callback_query(OpenMovieCb.filter())
    async def open_movie(
        callback: CallbackQuery, callback_data: OpenMovieCb, user_id: UUID
    ) -> None:
        card = await render_card(user_id, callback_data.movie_id)
        message = callback_message(callback)
        if card is None or message is None:
            await callback.answer(texts.OUTDATED, show_alert=True)
            return
        await callback.answer()
        text, markup = card
        await message.answer(text, reply_markup=markup)

    @router.callback_query(RefreshMovieCb.filter())
    async def refresh_movie(
        callback: CallbackQuery, callback_data: RefreshMovieCb, user_id: UUID
    ) -> None:
        await redraw_card(callback, user_id, callback_data.movie_id)

    @router.callback_query(StatusCb.filter())
    async def set_status(
        callback: CallbackQuery, callback_data: StatusCb, user_id: UUID
    ) -> None:
        await api.set_status(user_id, callback_data.movie_id, callback_data.status)
        await redraw_card(callback, user_id, callback_data.movie_id)

    @router.callback_query(UndoRemoveCb.filter())
    async def undo_remove(
        callback: CallbackQuery, callback_data: UndoRemoveCb, user_id: UUID
    ) -> None:
        await api.set_status(user_id, callback_data.movie_id, callback_data.status)
        await redraw_card(callback, user_id, callback_data.movie_id)

    @router.callback_query(AskRatingCb.filter())
    async def ask_rating(callback: CallbackQuery, callback_data: AskRatingCb) -> None:
        await callback.answer()
        message = callback_message(callback)
        if message is not None:
            await message.edit_reply_markup(
                reply_markup=keyboards.rating(callback_data.movie_id)
            )

    @router.callback_query(RateCb.filter())
    async def rate(
        callback: CallbackQuery, callback_data: RateCb, user_id: UUID
    ) -> None:
        await api.rate(user_id, callback_data.movie_id, callback_data.score)
        await redraw_card(callback, user_id, callback_data.movie_id)

    @router.callback_query(RemoveCb.filter())
    async def remove(
        callback: CallbackQuery, callback_data: RemoveCb, user_id: UUID
    ) -> None:
        movie_id = callback_data.movie_id
        item = await api.get_watchlist_item(user_id, movie_id)
        message = callback_message(callback)
        if item is None or message is None:
            await redraw_card(callback, user_id, movie_id)
            return
        await api.remove(user_id, movie_id)
        movie = await api.get_movie(movie_id)
        await callback.answer()
        await edit(
            message,
            texts.movie_card(movie, None, note=texts.REMOVED_NOTE),
            keyboards.removed(movie_id, item.status),
        )

    # --- my list -----------------------------------------------------------

    @router.callback_query(ListCb.filter())
    async def list_page(
        callback: CallbackQuery, callback_data: ListCb, user_id: UUID
    ) -> None:
        await callback.answer()
        message = callback_message(callback)
        if message is None:
            return
        status: WatchStatus | None = callback_data.status
        offset = callback_data.page * LIST_PAGE_SIZE
        page = await api.list_watchlist(user_id, status, LIST_PAGE_SIZE, offset)
        await edit(
            message,
            texts.watchlist_page(page, offset, status),
            keyboards.watchlist(page, status, callback_data.page),
        )

    # --- errors ------------------------------------------------------------

    @router.errors(ExceptionTypeFilter(ApiError))
    async def api_unavailable(event: ErrorEvent) -> None:
        logger.error("API call failed", exc_info=event.exception)
        update = event.update
        if update.message is not None:
            await update.message.answer(texts.API_UNAVAILABLE)
        elif update.callback_query is not None:
            await update.callback_query.answer(texts.API_UNAVAILABLE, show_alert=True)

    return router
