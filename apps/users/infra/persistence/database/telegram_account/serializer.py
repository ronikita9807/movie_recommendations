from apps.users.core.domain.telegram_account import TelegramAccount
from apps.users.infra.persistence.database.telegram_account.telegram_account import (
    TelegramAccountRow,
)


def serialize_telegram_account(account: TelegramAccount) -> TelegramAccountRow:
    return TelegramAccountRow(
        id=account.id,
        telegram_username=account.telegram_username,
        telegram_id=account.telegram_id,
        user_id=account.user_id,
        created_at=account.created_at,
        linked_at=account.linked_at,
    )
