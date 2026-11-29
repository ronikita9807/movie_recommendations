from typing import Protocol
from uuid import UUID

from apps.users.core.ports.dto.user import UserDTO


class UsersQueryService(Protocol):
    def get_by_id(self, user_id: UUID) -> UserDTO | None: ...

    def find_by_name(self, name: str) -> list[UserDTO]: ...
