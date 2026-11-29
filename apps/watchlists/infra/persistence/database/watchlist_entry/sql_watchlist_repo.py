from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from apps.shared.core.exceptions import ConflictError, NotFoundError
from apps.shared.infra.persistence.database.errors import (
    FOREIGN_KEY_VIOLATION,
    UNIQUE_VIOLATION,
    is_violation,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry
from apps.watchlists.core.ports.requires.watchlist_repo import WatchlistRepository
from apps.watchlists.infra.persistence.database.watchlist_entry.deserializer import (
    deserialize_watchlist_entry,
)
from apps.watchlists.infra.persistence.database.watchlist_entry.serializer import (
    serialize_watchlist_entry,
)
from apps.watchlists.infra.persistence.database.watchlist_entry.watchlist_entry import (
    WatchlistEntryRow,
)


class PostgreSQLWatchlistRepository(WatchlistRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get(self, user_id: UUID, movie_id: UUID) -> WatchlistEntry | None:
        row = self._get_row(user_id, movie_id)
        return deserialize_watchlist_entry(row) if row else None

    def add(self, entry: WatchlistEntry) -> None:
        self._db.session.add(serialize_watchlist_entry(entry))
        try:
            self._db.session.flush()
        except IntegrityError as error:
            if is_violation(error, UNIQUE_VIOLATION):
                raise ConflictError("Movie is already in the watchlist") from error
            if is_violation(error, FOREIGN_KEY_VIOLATION):
                raise NotFoundError("User or movie not found") from error
            raise

    def update(self, entry: WatchlistEntry) -> None:
        row = self._get_row(entry.user_id, entry.movie_id)
        if row is None:
            raise NotFoundError("Movie is not in the watchlist")
        row.status = entry.status.value
        row.updated_at = entry.updated_at

    def delete_one(self, user_id: UUID, movie_id: UUID) -> bool:
        stmt = (
            delete(WatchlistEntryRow)
            .where(
                WatchlistEntryRow.user_id == user_id,
                WatchlistEntryRow.movie_id == movie_id,
            )
            .returning(WatchlistEntryRow.id)
        )
        return self._db.session.execute(stmt).first() is not None

    def _get_row(self, user_id: UUID, movie_id: UUID) -> WatchlistEntryRow | None:
        stmt = select(WatchlistEntryRow).where(
            WatchlistEntryRow.user_id == user_id,
            WatchlistEntryRow.movie_id == movie_id,
        )
        return self._db.session.execute(stmt).scalar_one_or_none()
