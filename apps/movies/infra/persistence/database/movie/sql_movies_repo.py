from sqlalchemy import delete, exists, select

from apps.movies.core.domain.movie import Movie
from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.movies.infra.persistence.database.movie.serializer import serialize_movie
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMoviesRepository(MoviesRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def has_any(self) -> bool:
        return bool(self._db.session.scalar(select(exists().select_from(MovieRow))))

    def save(self, movies: list[Movie]) -> None:
        self._db.session.add_all([serialize_movie(movie) for movie in movies])

    def delete(self) -> None:
        self._db.session.execute(delete(MovieRow))
