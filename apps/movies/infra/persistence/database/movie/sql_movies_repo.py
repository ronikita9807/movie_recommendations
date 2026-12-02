from uuid import UUID

from sqlalchemy import delete, exists, select, text

from apps.movies.core.domain.movie import Movie, TitleKind
from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.infra.persistence.database.movie.deserializer import (
    deserialize_movie,
)
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.movies.infra.persistence.database.movie.serializer import (
    copy_movie_fields,
    serialize_movie,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMoviesRepository(MoviesRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def lock_catalog(self) -> None:
        # SHARE ROW EXCLUSIVE conflicts with itself and with writes (INSERT,
        # DELETE), but not with reads or with the FK checks of new reviews.
        # Released at commit/rollback.
        self._db.session.execute(
            text(f"LOCK TABLE {MovieRow.__tablename__} IN SHARE ROW EXCLUSIVE MODE")
        )

    def has_any(self) -> bool:
        return bool(self._db.session.scalar(select(exists().select_from(MovieRow))))

    def save(self, movies: list[Movie]) -> None:
        self._db.session.add_all([serialize_movie(movie) for movie in movies])

    def update(self, movies: list[Movie]) -> None:
        rows = {
            row.movie_id: row
            for row in self._db.session.execute(
                select(MovieRow).where(
                    MovieRow.movie_id.in_([movie.movie_id for movie in movies])
                )
            ).scalars()
        }
        for movie in movies:
            copy_movie_fields(movie, rows[movie.movie_id])

    def get_many(self, movie_ids: list[UUID]) -> list[Movie]:
        stmt = select(MovieRow).where(MovieRow.movie_id.in_(movie_ids))
        return [deserialize_movie(row) for row in self._db.session.scalars(stmt)]

    def get_by_tmdb_ids(self, kind: TitleKind, tmdb_ids: list[int]) -> list[Movie]:
        stmt = select(MovieRow).where(
            MovieRow.kind == kind.value, MovieRow.tmdb_id.in_(tmdb_ids)
        )
        return [deserialize_movie(row) for row in self._db.session.scalars(stmt)]

    def existing_tmdb_ids(self, kind: TitleKind, tmdb_ids: list[int]) -> set[int]:
        stmt = select(MovieRow.tmdb_id).where(
            MovieRow.kind == kind.value, MovieRow.tmdb_id.in_(tmdb_ids)
        )
        return {tmdb_id for tmdb_id in self._db.session.scalars(stmt) if tmdb_id}

    def least_recently_synced(self, limit: int) -> list[tuple[TitleKind, int]]:
        stmt = (
            select(MovieRow.kind, MovieRow.tmdb_id)
            .where(MovieRow.tmdb_id.is_not(None))
            .order_by(MovieRow.tmdb_synced_at.asc().nulls_first(), MovieRow.tmdb_id)
            .limit(limit)
        )
        return [
            (TitleKind(row.kind), row.tmdb_id)
            for row in self._db.session.execute(stmt)
            if row.tmdb_id is not None
        ]

    def unlinked_title_keys(self) -> list[tuple[UUID, str, int]]:
        stmt = select(MovieRow.movie_id, MovieRow.title, MovieRow.release_year).where(
            MovieRow.kind == TitleKind.MOVIE.value, MovieRow.tmdb_id.is_(None)
        )
        return [
            (row.movie_id, row.title, row.release_year)
            for row in self._db.session.execute(stmt)
        ]

    def delete(self) -> None:
        self._db.session.execute(delete(MovieRow))
