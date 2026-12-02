"""Import of a list sent as text: status -> list -> saved at once -> optional
removal of extra titles by their numbers.

The API parses, matches and saves; the bot keeps the numbered result of the
last import in memory so the user can remove what is wrong.
"""

import re
from uuid import UUID

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, User

from apps.bot import keyboards, texts
from apps.bot.api_client import MoviesApiClient, NotFoundError
from apps.bot.keyboards import ImportRemoveCb, ImportStatusCb
from apps.bot.memory import BotMemory, ImportSession
from apps.bot.messages import callback_message, edit

MENU_BUTTONS = {
    texts.BUTTON_BY_NAME,
    texts.BUTTON_BY_DESCRIPTION,
    texts.BUTTON_MY_LIST,
    texts.BUTTON_IMPORT,
}

_NUMBER_OR_RANGE = re.compile(r"(\d+)(?:\s*[-–—]\s*(\d+))?")


def parse_numbers(text: str, total: int) -> set[int] | None:
    """`3, 17 10-15` -> {3, 17, 10..15}; None if anything else is in the text
    or a number is outside 1..total."""
    numbers: set[int] = set()
    rest = _NUMBER_OR_RANGE.sub(" ", text)
    if rest.replace(",", " ").strip():
        return None
    for match in _NUMBER_OR_RANGE.finditer(text):
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if not 1 <= first <= last <= total:
            return None
        numbers.update(range(first, last + 1))
    return numbers or None


def build_import_router(api: MoviesApiClient, memory: BotMemory) -> Router:
    router = Router(name="import")

    def free_text(message: Message) -> bool:
        text = message.text or ""
        return text not in MENU_BUTTONS and not text.startswith("/")

    def awaiting_list(message: Message) -> bool:
        return (
            message.from_user is not None
            and message.from_user.id in memory.awaiting_import
            and free_text(message)
        )

    def awaiting_numbers(message: Message) -> bool:
        return (
            message.from_user is not None
            and message.from_user.id in memory.awaiting_removal
            and free_text(message)
        )

    @router.message(Command("import"))
    @router.message(F.text == texts.BUTTON_IMPORT)
    async def ask_status(message: Message, event_from_user: User) -> None:
        memory.cancel_pending(event_from_user.id)
        await message.answer(
            texts.ASK_IMPORT_STATUS, reply_markup=keyboards.import_status()
        )

    @router.callback_query(ImportStatusCb.filter())
    async def ask_list(
        callback: CallbackQuery, callback_data: ImportStatusCb, event_from_user: User
    ) -> None:
        await callback.answer()
        memory.cancel_pending(event_from_user.id)
        memory.awaiting_import[event_from_user.id] = callback_data.status
        message = callback_message(callback)
        if message is not None:
            await edit(message, texts.ask_import_list(callback_data.status), None)

    @router.message(F.text, awaiting_list)
    async def import_list(
        message: Message, bot: Bot, event_from_user: User, user_id: UUID
    ) -> None:
        status = memory.awaiting_import.pop(event_from_user.id)
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        placeholder = await message.answer(texts.IMPORTING)
        result = await api.import_text(user_id, message.text or "", status)
        parts = texts.import_result(result)
        session = ImportSession(id=next(memory.import_ids), added=result.added)
        if result.added:
            memory.imports[event_from_user.id] = session
        last_markup = keyboards.import_remove(session.id) if result.added else None
        await edit(placeholder, parts[0], last_markup if len(parts) == 1 else None)
        for number, part in enumerate(parts[1:], start=2):
            markup = last_markup if number == len(parts) else None
            await message.answer(part, reply_markup=markup)

    @router.callback_query(ImportRemoveCb.filter())
    async def ask_numbers(
        callback: CallbackQuery, callback_data: ImportRemoveCb, event_from_user: User
    ) -> None:
        session = memory.imports.get(event_from_user.id)
        if session is None or session.id != callback_data.session:
            await callback.answer(texts.OUTDATED, show_alert=True)
            return
        await callback.answer()
        memory.cancel_pending(event_from_user.id)
        memory.awaiting_removal.add(event_from_user.id)
        message = callback_message(callback)
        if message is not None:
            await message.answer(texts.ask_numbers_to_remove(len(session.added)))

    @router.message(F.text, awaiting_numbers)
    async def remove_numbers(
        message: Message, event_from_user: User, user_id: UUID
    ) -> None:
        session = memory.imports.get(event_from_user.id)
        if session is None:
            memory.awaiting_removal.discard(event_from_user.id)
            await message.answer(texts.OUTDATED)
            return
        numbers = parse_numbers(message.text or "", len(session.added))
        if numbers is None:
            await message.answer(texts.bad_numbers(len(session.added)))
            return
        memory.awaiting_removal.discard(event_from_user.id)
        removed: list[str] = []
        for number in sorted(numbers - session.removed):
            movie = session.added[number - 1]
            try:
                await api.remove(user_id, movie.movie_id)
            except NotFoundError:
                pass  # already removed from the list by hand
            session.removed.add(number)
            removed.append(movie.title_ru or movie.title)
        markup = keyboards.import_remove(session.id) if session.remaining else None
        await message.answer(
            texts.removed_from_list(removed, session.remaining), reply_markup=markup
        )

    return router
