from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from apps.shared.core.exceptions import ObjectExistsException
from apps.shared.infra.persistence.database.errors import UNIQUE_VIOLATION, is_violation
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

    def delete(self) -> None:
        self._db.session.execute(delete(UserRow))
