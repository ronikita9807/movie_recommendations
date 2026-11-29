"""Telegram bot entry point: `python -m apps.bot` (long polling)."""

import asyncio
import logging

import httpx
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from apps.bot import texts
from apps.bot.api_client import MoviesApiClient
from apps.bot.handlers import build_router
from apps.bot.memory import BotMemory
from apps.routers.api.security import API_KEY_HEADER
from apps.shared.settings import get_bot_settings

# Description search loads the embedding model on its first call after a deploy.
API_TIMEOUT_SECONDS = 60


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = get_bot_settings()
    async with httpx.AsyncClient(
        base_url=settings.api_base_url,
        headers={API_KEY_HEADER: settings.api_key.get_secret_value()},
        timeout=API_TIMEOUT_SECONDS,
    ) as http:
        bot = Bot(
            token=settings.telegram_bot_token.get_secret_value(),
            default=DefaultBotProperties(
                parse_mode=ParseMode.HTML, link_preview_is_disabled=True
            ),
        )
        dispatcher = Dispatcher()
        dispatcher.include_router(
            build_router(MoviesApiClient(http), BotMemory(), settings.admin_contact)
        )
        await bot.set_my_commands(
            [
                BotCommand(command=command, description=description)
                for command, description in texts.COMMANDS.items()
            ]
        )
        await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
