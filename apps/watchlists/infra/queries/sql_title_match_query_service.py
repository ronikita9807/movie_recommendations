from collections.abc import Collection
from uuid import UUID

from sqlalchemy import func, or_, select

from apps.movies.core.domain.movie import TitleKind
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.shared.infra.persistence.database.like import LIKE_ESCAPE, escape_like
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.watchlists.core.ports.dto.text_import import TitleCandidateDTO
from apps.watchlists.core.ports.queries.title_match_query_service import (
    TitleMatchQueryService,
)
from apps.watchlists.infra.persistence.database.watchlist_entry.watchlist_entry import (
    WatchlistEntryRow,
)


class PostgreSQLTitleMatchQueryService(TitleMatchQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def find_candidates(self, title: str, limit: int) -> list[TitleCandidateDTO]:
        # ILIKE without wildcards = equal ignoring case (short titles like "Up"
        # have too few trigrams to be "similar"); `%` = pg_trgm similarity.
        # Both use the trigram indexes on title and title_ru.
        exact = escape_like(title)
        similarity = func.greatest(
            func.similarity(MovieRow.title, title),
            func.coalesce(func.similarity(MovieRow.title_ru, title), 0),
        )
        stmt = (
            select(MovieRow)
            .where(
                or_(
                    MovieRow.title.ilike(exact, escape=LIKE_ESCAPE),
                    MovieRow.title_ru.ilike(exact, escape=LIKE_ESCAPE),
                    MovieRow.title.op("%")(title),
                    MovieRow.title_ru.op("%")(title),
                )
            )
            .order_by(
                similarity.desc(),
                MovieRow.tmdb_votes.desc().nulls_last(),
                MovieRow.release_year.desc(),
            )
            .limit(limit)
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [
                TitleCandidateDTO(
                    movie_id=row.movie_id,
                    kind=TitleKind(row.kind),
                    title=row.title,
                    title_ru=row.title_ru,
                    release_year=row.release_year,
                    tmdb_votes=row.tmdb_votes,
                )
                for row in rows
            ]

    def movie_ids_in_watchlist(
        self, user_id: UUID, movie_ids: Collection[UUID]
    ) -> set[UUID]:
        stmt = select(WatchlistEntryRow.movie_id).where(
            WatchlistEntryRow.user_id == user_id,
            WatchlistEntryRow.movie_id.in_(list(movie_ids)),
        )
        with self._db.transaction():
            return set(self._db.session.execute(stmt).scalars().all())
