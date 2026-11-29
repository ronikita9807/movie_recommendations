from typing import Protocol
from uuid import UUID

from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry


class WatchlistRepository(Protocol):
    def get(self, user_id: UUID, movie_id: UUID) -> WatchlistEntry | None: ...

    def add(self, entry: WatchlistEntry) -> None:
        """Raise NotFoundError if the user or the movie does not exist,
        ConflictError if the movie is already in the list."""
        ...

    def update(self, entry: WatchlistEntry) -> None: ...

    def delete_one(self, user_id: UUID, movie_id: UUID) -> bool:
        """Return False if there was nothing to delete."""
        ...
