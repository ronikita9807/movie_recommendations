from typing import Protocol
from uuid import UUID

from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO


class WatchlistQueryService(Protocol):
    def get_item(self, user_id: UUID, movie_id: UUID) -> WatchlistItemDTO | None: ...

    def list_items(
        self, user_id: UUID, status: WatchStatus | None, limit: int, offset: int
    ) -> WatchlistPageDTO:
        """Watching first, then planned, then watched; recently changed first."""
        ...
