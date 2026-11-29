from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from apps.shared.core.exceptions import ObjectExistsException
from apps.shared.infra.persistence.database.errors import UNIQUE_VIOLATION, is_violation
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.users.core.domain.user import User
from apps.users.core.ports.requires.users_repo import UsersRepository
from apps.users.infra.persistence.database.user.deserializer import deserialize_user
from apps.users.infra.persistence.database.user.serializer import serialize_user
from apps.users.infra.persistence.database.user.user import UserRow


class PostgreSQLUsersRepository(UsersRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def save(self, user: User) -> None:
        self._db.session.add(serialize_user(user))
        try:
            # uq_users_user_name guarantees uniqueness, also under concurrency.
            self._db.session.flush()
        except IntegrityError as error:
            if is_violation(error, UNIQUE_VIOLATION):
                raise ObjectExistsException(
                    "User already exists in database"
                ) from error
            raise

    def get(self, user_id: UUID) -> User | None:
        row = self._db.session.get(UserRow, user_id)
        return deserialize_user(row) if row else None

    def user_name_taken(self, user_name: str) -> bool:
        stmt = select(UserRow.user_id).where(UserRow.user_name == user_name)
        return self._db.session.execute(stmt).first() is not None

    def delete_one(self, user_id: UUID) -> bool:
        stmt = (
            delete(UserRow).where(UserRow.user_id == user_id).returning(UserRow.user_id)
        )
        return self._db.session.execute(stmt).first() is not None

    def delete(self) -> None:
        self._db.session.execute(delete(UserRow))
