from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry, WatchStatus
from apps.watchlists.infra.persistence.database.watchlist_entry.watchlist_entry import (
    WatchlistEntryRow,
)


def deserialize_watchlist_entry(row: WatchlistEntryRow) -> WatchlistEntry:
    return WatchlistEntry(
        id=row.id,
        user_id=row.user_id,
        movie_id=row.movie_id,
        status=WatchStatus(row.status),
        added_at=row.added_at,
        updated_at=row.updated_at,
    )
