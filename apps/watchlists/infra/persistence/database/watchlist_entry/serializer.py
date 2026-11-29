from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry
from apps.watchlists.infra.persistence.database.watchlist_entry.watchlist_entry import (
    WatchlistEntryRow,
)


def serialize_watchlist_entry(entry: WatchlistEntry) -> WatchlistEntryRow:
    return WatchlistEntryRow(
        id=entry.id,
        user_id=entry.user_id,
        movie_id=entry.movie_id,
        status=entry.status.value,
        added_at=entry.added_at,
        updated_at=entry.updated_at,
    )
