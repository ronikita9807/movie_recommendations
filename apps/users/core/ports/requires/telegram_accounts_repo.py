from typing import Protocol
from uuid import UUID

from apps.users.core.domain.telegram_account import TelegramAccount


class TelegramAccountsRepository(Protocol):
    def add(self, account: TelegramAccount) -> None:
        """Raise ObjectExistsException if the username is already invited."""
        ...

    def get(self, account_id: UUID) -> TelegramAccount | None: ...

    def get_by_telegram_id(self, telegram_id: int) -> TelegramAccount | None: ...

    def get_invite_for_update(self, telegram_username: str) -> TelegramAccount | None:
        """Not yet linked invite for this username, locked until the end of the
        transaction (two concurrent /start must not both link it)."""
        ...

    def update(self, account: TelegramAccount) -> None: ...

    def delete_one(self, account_id: UUID) -> bool: ...
