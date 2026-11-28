from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import delete, exists, select

from apps.movies.core.domain.movie import Movie
from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.infra.persistence.database.movie.deserializer import deserialize_movie
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.movies.infra.persistence.database.movie.serializer import serialize_movie
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMoviesRepository(MoviesRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_by_id(self, movie_id: UUID) -> Movie | None:
        stmt = select(MovieRow).where(MovieRow.movie_id == movie_id)
        movie_row = self._db.session.execute(stmt).scalar_one_or_none()
        return deserialize_movie(movie_row) if movie_row else None

    def get_all_movies(self, batch_size: int = 100) -> Iterable[Movie]:
        stmt = select(MovieRow).execution_options(yield_per=batch_size)
        for movie_row in self._db.session.execute(stmt).scalars():
            yield deserialize_movie(movie_row)

    def has_any(self) -> bool:
        return bool(self._db.session.scalar(select(exists().select_from(MovieRow))))

    def save(self, movies: list[Movie]) -> None:
        self._db.session.add_all([serialize_movie(movie) for movie in movies])

    def delete(self) -> None:
        self._db.session.execute(delete(MovieRow))
