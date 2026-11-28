from sqlalchemy import delete, select

from apps.shared.infra.exceptions.base_exceptions import ObjectExistsException
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.users.core.domain.user import User
from apps.users.core.ports.requires.users_repo import UsersRepository
from apps.users.infra.persistence.database.user.serializer import serialize_user
from apps.users.infra.persistence.database.user.user import UserRow


class PostgreSQLUsersRepository(UsersRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def save(self, user: User) -> None:
        stmt = select(UserRow.user_id).where(UserRow.user_name == user.user_name)
        if self._db.session.execute(stmt).first() is not None:
            raise ObjectExistsException("User already exists in database")
        self._db.session.add(serialize_user(user))

    def delete(self) -> None:
        self._db.session.execute(delete(UserRow))
