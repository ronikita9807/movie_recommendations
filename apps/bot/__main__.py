"""Telegram bot entry point: `python -m apps.bot` (long polling)."""

import asyncio
import logging

import httpx
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BotCommand, BotCommandScopeChat

from apps.bot import texts
from apps.bot.admin import build_admin_router
from apps.bot.api_client import MoviesApiClient
from apps.bot.handlers import build_router
from apps.bot.memory import BotMemory
from apps.routers.api.security import API_KEY_HEADER
from apps.shared.settings import get_bot_settings

logger = logging.getLogger(__name__)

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
        api, memory = MoviesApiClient(http), BotMemory()
        dispatcher = Dispatcher()
        # First: admin commands must not be taken as search queries.
        dispatcher.include_routers(
            build_admin_router(api, memory, settings.admin_telegram_ids),
            build_router(api, memory, settings.admin_contact),
        )
        await set_commands(bot, settings.admin_telegram_ids)
        await dispatcher.start_polling(bot)


async def set_commands(bot: Bot, admin_ids: frozenset[int]) -> None:
    commands = [BotCommand(command=c, description=d) for c, d in texts.COMMANDS.items()]
    await bot.set_my_commands(commands)
    admin_commands = commands + [
        BotCommand(command=c, description=d) for c, d in texts.ADMIN_COMMANDS.items()
    ]
    for admin_id in admin_ids:
        try:
            await bot.set_my_commands(
                admin_commands, scope=BotCommandScopeChat(chat_id=admin_id)
            )
        except TelegramBadRequest:
            # The admin has not started the bot yet: the commands still work.
            logger.warning("Cannot set admin commands for %s", admin_id)


if __name__ == "__main__":
    asyncio.run(main())
