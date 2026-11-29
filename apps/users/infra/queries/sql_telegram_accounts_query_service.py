from sqlalchemy import select

from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.users.core.ports.dto.telegram_account import TelegramAccountDTO
from apps.users.core.ports.queries.telegram_accounts_query_service import (
    TelegramAccountsQueryService,
)
from apps.users.infra.persistence.database.telegram_account.telegram_account import (
    TelegramAccountRow,
)


class PostgreSQLTelegramAccountsQueryService(TelegramAccountsQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def list_all(self) -> list[TelegramAccountDTO]:
        stmt = select(TelegramAccountRow).order_by(
            TelegramAccountRow.linked_at.is_not(None),
            TelegramAccountRow.created_at.desc(),
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [
                TelegramAccountDTO(
                    telegram_account_id=row.id,
                    telegram_username=row.telegram_username,
                    telegram_id=row.telegram_id,
                    user_id=row.user_id,
                    created_at=row.created_at,
                    linked_at=row.linked_at,
                )
                for row in rows
            ]
