import re
from datetime import UTC, datetime
from typing import Annotated, Self
from uuid import uuid4

from pydantic import UUID4, AfterValidator, Field, model_validator

from apps.shared.core.domain.base import BaseDomainModel

# Telegram usernames: 5-32 characters, Latin letters, digits and underscores.
_USERNAME = re.compile(r"[a-z0-9_]{5,32}")


def normalize_telegram_username(value: str) -> str:
    """`@Harry_Potter ` -> `harry_potter`: Telegram usernames are case-insensitive."""
    username = value.strip().removeprefix("@").lower()
    if not _USERNAME.fullmatch(username):
        raise ValueError(
            "Telegram username must be 5-32 characters: Latin letters, digits, _"
        )
    return username


TelegramUsername = Annotated[str, AfterValidator(normalize_telegram_username)]
TelegramId = Annotated[int, Field(gt=0)]


def _now() -> datetime:
    return datetime.now(UTC)


class TelegramAccount(BaseDomainModel):
    """Access to the bot, separate from the user's personal data.

    An *invite* has only `telegram_username`. On the first /start it becomes
    *linked*: `telegram_id`, `user_id` and `linked_at` are set together, and from
    then on the account is identified by `telegram_id` only (usernames can be
    changed or taken over by someone else).
    """

    id: UUID4 = Field(default_factory=uuid4)
    telegram_username: TelegramUsername | None = None
    telegram_id: TelegramId | None = None
    user_id: UUID4 | None = None
    created_at: datetime = Field(default_factory=_now)
    linked_at: datetime | None = None

    @model_validator(mode="after")
    def _check_state(self) -> Self:
        if self.telegram_username is None and self.telegram_id is None:
            raise ValueError("Telegram account needs a username or an id")
        link_fields = (self.telegram_id, self.user_id, self.linked_at)
        if len({field is None for field in link_fields}) != 1:
            raise ValueError("telegram_id, user_id and linked_at are set together")
        return self

    @property
    def is_linked(self) -> bool:
        return self.telegram_id is not None

    def linked_to(self, telegram_id: int, user_id: UUID4) -> TelegramAccount:
        """The same invite, linked to the Telegram user and our user."""
        if self.is_linked:
            raise ValueError("Telegram account is already linked")
        # A new validated model: assigning the three fields one by one would
        # pass through invalid intermediate states.
        return TelegramAccount.model_validate(
            {
                **self.model_dump(),
                "telegram_id": telegram_id,
                "user_id": user_id,
                "linked_at": _now(),
            }
        )
