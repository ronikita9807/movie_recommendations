from typing import Protocol
from uuid import UUID

from apps.users.core.domain.user import User


class UsersRepository(Protocol):
    def save(self, user: User) -> None:
        """Raise ObjectExistsException if `user_name` is already taken."""
        ...

    def get(self, user_id: UUID) -> User | None: ...

    def user_name_taken(self, user_name: str) -> bool: ...

    def delete_one(self, user_id: UUID) -> bool:
        """Delete the user with their reviews, watchlist and Telegram account
        (ON DELETE CASCADE); return False if there was nothing to delete."""
        ...

    def delete(self) -> None: ...
