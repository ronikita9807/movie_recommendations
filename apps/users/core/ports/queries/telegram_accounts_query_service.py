from typing import Protocol

from apps.users.core.ports.dto.telegram_account import TelegramAccountDTO


class TelegramAccountsQueryService(Protocol):
    def list_all(self) -> list[TelegramAccountDTO]:
        """Invites first (newest first), then linked accounts."""
        ...
