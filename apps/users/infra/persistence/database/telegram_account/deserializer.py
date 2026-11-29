from apps.users.core.domain.telegram_account import TelegramAccount
from apps.users.infra.persistence.database.telegram_account.telegram_account import (
    TelegramAccountRow,
)


def deserialize_telegram_account(row: TelegramAccountRow) -> TelegramAccount:
    return TelegramAccount(
        id=row.id,
        telegram_username=row.telegram_username,
        telegram_id=row.telegram_id,
        user_id=row.user_id,
        created_at=row.created_at,
        linked_at=row.linked_at,
    )
