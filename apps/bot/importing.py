"""Import of a list sent as text: parse -> resolve ambiguous titles -> status.

The API parses and matches; the bot keeps the choices in memory until the
user picks a status, then adds everything with one request.
"""

from uuid import UUID

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, User

from apps.bot import keyboards, texts
from apps.bot.api_client import MoviesApiClient
from apps.bot.keyboards import (
    IMPORT_SKIP_CHOICE,
    ImportCancelCb,
    ImportPickCb,
    ImportStatusCb,
)
from apps.bot.memory import BotMemory, ImportSession
from apps.bot.messages import callback_message, edit
from apps.watchlists.core.ports.dto.text_import import (
    ImportPreviewDTO,
    MatchStatus,
)

MENU_BUTTONS = {
    texts.BUTTON_BY_NAME,
    texts.BUTTON_BY_DESCRIPTION,
    texts.BUTTON_MY_LIST,
    texts.BUTTON_IMPORT,
}


def _new_session(session_id: int, preview: ImportPreviewDTO) -> ImportSession:
    return ImportSession(
        id=session_id,
        items=preview.items,
        chosen={
            index: item.candidates[0].movie_id
            for index, item in enumerate(preview.items)
            if item.status is MatchStatus.MATCHED and not item.in_list
        },
        pending=[
            index
            for index, item in enumerate(preview.items)
            if item.status is MatchStatus.AMBIGUOUS
        ],
    )


def _next_step(session: ImportSession) -> tuple[str, InlineKeyboardMarkup | None]:
    """The question about the next ambiguous title, then the status choice."""
    if session.pending:
        index = session.pending[0]
        total = sum(1 for i in session.items if i.status is MatchStatus.AMBIGUOUS)
        item = session.items[index]
        return (
            texts.import_question(item, total - len(session.pending) + 1, total),
            keyboards.import_choice(session.id, index, item.candidates),
        )
    if not session.chosen:
        return texts.IMPORT_NOTHING_TO_ADD, None
    return (
        f"{texts.ASK_IMPORT_STATUS} Названий: {len(set(session.chosen.values()))}.",
        keyboards.import_status(session.id),
    )


def build_import_router(api: MoviesApiClient, memory: BotMemory) -> Router:
    router = Router(name="import")

    def awaiting_list(message: Message) -> bool:
        text = message.text or ""
        return (
            message.from_user is not None
            and message.from_user.id in memory.awaiting_import
            and text not in MENU_BUTTONS
            and not text.startswith("/")
        )

    def current(telegram_id: int, session_id: int) -> ImportSession | None:
        session = memory.imports.get(telegram_id)
        return session if session is not None and session.id == session_id else None

    @router.message(Command("import"))
    @router.message(F.text == texts.BUTTON_IMPORT)
    async def ask_list(message: Message, event_from_user: User) -> None:
        memory.awaiting_import.add(event_from_user.id)
        await message.answer(texts.ASK_IMPORT)

    @router.message(F.text, awaiting_list)
    async def import_list(
        message: Message, bot: Bot, event_from_user: User, user_id: UUID
    ) -> None:
        memory.awaiting_import.discard(event_from_user.id)
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        placeholder = await message.answer(texts.IMPORTING)
        preview = await api.import_text(user_id, message.text or "")
        if not any(i.status is not MatchStatus.NOT_FOUND for i in preview.items):
            await edit(placeholder, texts.IMPORT_NOTHING_FOUND, None)
            return
        await edit(placeholder, texts.import_summary(preview), None)
        session = _new_session(next(memory.import_ids), preview)
        text, markup = _next_step(session)
        if markup is not None:
            memory.imports[event_from_user.id] = session
        await message.answer(text, reply_markup=markup)

    @router.callback_query(ImportPickCb.filter())
    async def pick(
        callback: CallbackQuery, callback_data: ImportPickCb, event_from_user: User
    ) -> None:
        session = current(event_from_user.id, callback_data.session)
        message = callback_message(callback)
        if (
            session is None
            or message is None
            or not session.pending
            or session.pending[0] != callback_data.item
        ):
            await callback.answer(texts.OUTDATED, show_alert=True)
            return
        await callback.answer()
        session.pending.pop(0)
        if callback_data.choice != IMPORT_SKIP_CHOICE:
            candidates = session.items[callback_data.item].candidates
            session.chosen[callback_data.item] = candidates[
                callback_data.choice
            ].movie_id
        text, markup = _next_step(session)
        if markup is None:
            memory.imports.pop(event_from_user.id, None)
        await edit(message, text, markup)

    @router.callback_query(ImportStatusCb.filter())
    async def add_with_status(
        callback: CallbackQuery,
        callback_data: ImportStatusCb,
        event_from_user: User,
        user_id: UUID,
    ) -> None:
        session = current(event_from_user.id, callback_data.session)
        message = callback_message(callback)
        if session is None or message is None or session.pending:
            await callback.answer(texts.OUTDATED, show_alert=True)
            return
        result = await api.add_many(
            user_id, list(dict.fromkeys(session.chosen.values())), callback_data.status
        )
        memory.imports.pop(event_from_user.id, None)
        await callback.answer()
        await edit(message, texts.import_done(result.added, result.skipped), None)

    @router.callback_query(ImportCancelCb.filter())
    async def cancel(
        callback: CallbackQuery, callback_data: ImportCancelCb, event_from_user: User
    ) -> None:
        await callback.answer()
        if current(event_from_user.id, callback_data.session) is not None:
            memory.imports.pop(event_from_user.id, None)
        message = callback_message(callback)
        if message is not None:
            await edit(message, texts.IMPORT_CANCELLED, None)

    return router
