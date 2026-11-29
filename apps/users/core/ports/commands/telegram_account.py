from typing import Annotated

from pydantic import ConfigDict, Field

from apps.shared.core.ports.commands import PublicCommand
from apps.users.core.domain.telegram_account import TelegramId, TelegramUsername


class TelegramInvitePublicCommand(PublicCommand):
    """Give a Telegram user access to the bot by their username."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"telegramUsername": "@harry_potter"}]}
    )

    telegram_username: TelegramUsername


class TelegramLoginPublicCommand(PublicCommand):
    """Sent by the bot on /start with the data Telegram gives about the user."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "telegramId": 123456789,
                    "telegramUsername": "harry_potter",
                    "firstName": "Harry",
                }
            ]
        }
    )

    telegram_id: TelegramId
    # Not every Telegram user has a username.
    telegram_username: TelegramUsername | None = None
    first_name: Annotated[str, Field(min_length=1, max_length=64)]
