from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from apps.shared.core.exceptions import ConflictError, ObjectExistsException
from apps.shared.infra.persistence.database.errors import UNIQUE_VIOLATION, is_violation
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.users.core.domain.telegram_account import TelegramAccount
from apps.users.core.ports.requires.telegram_accounts_repo import (
    TelegramAccountsRepository,
)
from apps.users.infra.persistence.database.telegram_account.deserializer import (
    deserialize_telegram_account,
)
from apps.users.infra.persistence.database.telegram_account.serializer import (
    serialize_telegram_account,
)
from apps.users.infra.persistence.database.telegram_account.telegram_account import (
    TelegramAccountRow,
)


class PostgreSQLTelegramAccountsRepository(TelegramAccountsRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def add(self, account: TelegramAccount) -> None:
        self._db.session.add(serialize_telegram_account(account))
        try:
            self._db.session.flush()
        except IntegrityError as error:
            if is_violation(error, UNIQUE_VIOLATION):
                raise ObjectExistsException(
                    "This Telegram username is already invited"
                ) from error
            raise

    def get(self, account_id: UUID) -> TelegramAccount | None:
        row = self._db.session.get(TelegramAccountRow, account_id)
        return deserialize_telegram_account(row) if row else None

    def get_by_telegram_id(self, telegram_id: int) -> TelegramAccount | None:
        stmt = select(TelegramAccountRow).where(
            TelegramAccountRow.telegram_id == telegram_id
        )
        row = self._db.session.execute(stmt).scalar_one_or_none()
        return deserialize_telegram_account(row) if row else None

    def get_invite_for_update(self, telegram_username: str) -> TelegramAccount | None:
        stmt = (
            select(TelegramAccountRow)
            .where(
                TelegramAccountRow.telegram_username == telegram_username,
                TelegramAccountRow.telegram_id.is_(None),
            )
            .with_for_update()
        )
        row = self._db.session.execute(stmt).scalar_one_or_none()
        return deserialize_telegram_account(row) if row else None

    def update(self, account: TelegramAccount) -> None:
        row = self._db.session.get(TelegramAccountRow, account.id)
        if row is None:
            raise ConflictError("Telegram account was deleted")
        row.telegram_username = account.telegram_username
        row.telegram_id = account.telegram_id
        row.user_id = account.user_id
        row.linked_at = account.linked_at
        try:
            self._db.session.flush()
        except IntegrityError as error:
            if is_violation(error, UNIQUE_VIOLATION):
                raise ConflictError(
                    "This Telegram user is already linked to another account"
                ) from error
            raise

    def delete_one(self, account_id: UUID) -> bool:
        stmt = (
            delete(TelegramAccountRow)
            .where(TelegramAccountRow.id == account_id)
            .returning(TelegramAccountRow.id)
        )
        return self._db.session.execute(stmt).first() is not None
