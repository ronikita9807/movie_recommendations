from uuid import UUID

from sqlalchemy import select

from apps.movies.core.ports.dto.movie import MovieDTO, MovieShortDTO
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMoviesQueryService(MoviesQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_movies_by_ids(self, movie_ids: list[UUID]) -> list[MovieDTO]:
        stmt = select(MovieRow).where(MovieRow.movie_id.in_(movie_ids))
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [self._deserialize_movie(row) for row in rows]

    def get_all_movies(self) -> list[MovieShortDTO]:
        stmt = select(MovieRow.movie_id, MovieRow.title, MovieRow.plot)
        with self._db.transaction():
            rows = self._db.session.execute(stmt).all()
            return [
                MovieShortDTO(movie_id=row.movie_id, title=row.title, plot=row.plot)
                for row in rows
            ]

    def find_by_name(self, name: str) -> list[MovieDTO]:
        pattern = f"%{name}%"
        stmt = select(MovieRow).where(MovieRow.title.ilike(pattern))
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [self._deserialize_movie(row) for row in rows]

    @staticmethod
    def _deserialize_movie(movie_row: MovieRow) -> MovieDTO:
        return MovieDTO(
            release_year=movie_row.release_year,
            title=movie_row.title,
            origin=movie_row.origin,
            director=movie_row.director,
            cast=movie_row.cast,
            genre=movie_row.genre,
            wiki_page=movie_row.wiki_page,
            plot=movie_row.plot,
        )
