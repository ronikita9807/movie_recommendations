from uuid import UUID

from sqlalchemy import Row, Select, and_, case, func, select

from apps.movies.core.domain.movie import TitleKind
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO
from apps.watchlists.core.ports.queries.watchlist_query_service import (
    WatchlistQueryService,
)
from apps.watchlists.infra.persistence.database.watchlist_entry.watchlist_entry import (
    WatchlistEntryRow,
)

_STATUS_ORDER = case(
    {
        WatchStatus.WATCHING.value: 0,
        WatchStatus.PLANNED.value: 1,
        WatchStatus.WATCHED.value: 2,
    },
    value=WatchlistEntryRow.status,
)


class PostgreSQLWatchlistQueryService(WatchlistQueryService):
    """Reads the list joined with movies (title, year) and reviews (own score)."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_item(self, user_id: UUID, movie_id: UUID) -> WatchlistItemDTO | None:
        stmt = _items().where(
            WatchlistEntryRow.user_id == user_id,
            WatchlistEntryRow.movie_id == movie_id,
        )
        with self._db.transaction():
            row = self._db.session.execute(stmt).one_or_none()
            return _to_dto(row) if row else None

    def list_items(
        self, user_id: UUID, status: WatchStatus | None, limit: int, offset: int
    ) -> WatchlistPageDTO:
        conditions = [WatchlistEntryRow.user_id == user_id]
        if status is not None:
            conditions.append(WatchlistEntryRow.status == status.value)
        items_stmt = (
            _items()
            .where(*conditions)
            .order_by(
                _STATUS_ORDER,
                WatchlistEntryRow.updated_at.desc(),
                WatchlistEntryRow.id,  # stable pages when timestamps are equal
            )
            .limit(limit)
            .offset(offset)
        )
        total_stmt = (
            select(func.count()).select_from(WatchlistEntryRow).where(*conditions)
        )
        with self._db.transaction():
            rows = self._db.session.execute(items_stmt).all()
            total = self._db.session.execute(total_stmt).scalar_one()
            return WatchlistPageDTO(items=[_to_dto(row) for row in rows], total=total)


# score is NULL when the user has not rated the movie (outer join).
_ItemColumns = tuple[WatchlistEntryRow, MovieRow, int]


def _items() -> Select[*_ItemColumns]:
    return (
        select(WatchlistEntryRow, MovieRow, ReviewRow.score)
        .join(MovieRow, MovieRow.movie_id == WatchlistEntryRow.movie_id)
        .outerjoin(
            ReviewRow,
            and_(
                ReviewRow.user_id == WatchlistEntryRow.user_id,
                ReviewRow.movie_id == WatchlistEntryRow.movie_id,
            ),
        )
    )


def _to_dto(row: Row[*_ItemColumns]) -> WatchlistItemDTO:
    entry, movie = row[0], row[1]
    score: int | None = row[2]
    return WatchlistItemDTO(
        movie_id=movie.movie_id,
        kind=TitleKind(movie.kind),
        title=movie.title,
        title_ru=movie.title_ru,
        release_year=movie.release_year,
        genre=movie.genre,
        status=WatchStatus(entry.status),
        added_at=entry.added_at,
        updated_at=entry.updated_at,
        my_score=score,
    )
