from uuid import UUID

from sqlalchemy import select

from apps.shared.infra.persistence.database.like import LIKE_ESCAPE, contains_pattern
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.users.core.ports.dto.user import UserDTO
from apps.users.core.ports.queries.users_query_service import UsersQueryService
from apps.users.infra.persistence.database.user.user import UserRow


class PostgreSQLUsersQueryService(UsersQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_by_id(self, user_id: UUID) -> UserDTO | None:
        with self._db.transaction():
            row = self._db.session.get(UserRow, user_id)
            return self._deserialize_user(row) if row else None

    def find_by_name(self, name: str) -> list[UserDTO]:
        stmt = (
            select(UserRow)
            .where(UserRow.user_name.ilike(contains_pattern(name), escape=LIKE_ESCAPE))
            .order_by(UserRow.user_name)
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [self._deserialize_user(row) for row in rows]

    @staticmethod
    def _deserialize_user(user_row: UserRow) -> UserDTO:
        return UserDTO(
            user_id=user_row.user_id,
            name=user_row.name,
            surname=user_row.surname,
            user_name=user_row.user_name,
            email=user_row.email,
        )
