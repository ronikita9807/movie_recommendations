"""Helpers for editing bot messages, shared by the routers."""

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message


async def edit(
    message: Message, text: str, markup: InlineKeyboardMarkup | None
) -> None:
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        # Pressing a button that leads to the same content is not an error.
        if "message is not modified" not in str(error):
            raise


def callback_message(callback: CallbackQuery) -> Message | None:
    # Messages older than 48 hours come as InaccessibleMessage.
    return callback.message if isinstance(callback.message, Message) else None
