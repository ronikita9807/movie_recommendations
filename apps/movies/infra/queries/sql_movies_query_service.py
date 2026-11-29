from uuid import UUID

from sqlalchemy import func, select

from apps.movies.core.ports.dto.movie import MovieDTO, MovieShortDTO
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.movies.infra.persistence.database.movie_vector.movie_vector import (
    MovieVectorRow,
)
from apps.shared.infra.persistence.database.like import LIKE_ESCAPE, contains_pattern
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMoviesQueryService(MoviesQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_movies_by_ids(self, movie_ids: list[UUID]) -> list[MovieDTO]:
        """Return movies in the order of `movie_ids` (e.g. by relevance)."""
        stmt = select(MovieRow).where(MovieRow.movie_id.in_(movie_ids))
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            by_id = {row.movie_id: self._deserialize_movie(row) for row in rows}
        return [by_id[movie_id] for movie_id in movie_ids if movie_id in by_id]

    def get_movies_without_vectors(self) -> list[MovieShortDTO]:
        stmt = (
            select(MovieRow.movie_id, MovieRow.title, MovieRow.plot)
            .outerjoin(MovieVectorRow, MovieVectorRow.movie_id == MovieRow.movie_id)
            .where(MovieVectorRow.movie_id.is_(None))
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).all()
            return [
                MovieShortDTO(movie_id=row.movie_id, title=row.title, plot=row.plot)
                for row in rows
            ]

    def find_by_name(self, name: str, limit: int) -> list[MovieDTO]:
        # ILIKE on the column itself (not lower(title)) so that the trigram
        # index ix_movie_title_trgm is used.
        title = func.lower(MovieRow.title)
        query = name.lower()
        stmt = (
            select(MovieRow)
            .where(MovieRow.title.ilike(contains_pattern(name), escape=LIKE_ESCAPE))
            .order_by(
                (title == query).desc(),
                func.starts_with(title, query).desc(),
                MovieRow.title,
                MovieRow.release_year,
            )
            .limit(limit)
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [self._deserialize_movie(row) for row in rows]

    @staticmethod
    def _deserialize_movie(movie_row: MovieRow) -> MovieDTO:
        return MovieDTO(
            movie_id=movie_row.movie_id,
            release_year=movie_row.release_year,
            title=movie_row.title,
            origin=movie_row.origin,
            director=movie_row.director,
            cast=movie_row.cast,
            genre=movie_row.genre,
            wiki_page=movie_row.wiki_page,
            plot=movie_row.plot,
        )
