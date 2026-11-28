from uuid import UUID

from sqlalchemy import delete, select

from apps.movies.core.domain.movie_vector import MovieVector
from apps.movies.core.ports.requires.movie_vectors_repo import MovieVectorsRepository
from apps.movies.infra.persistence.database.movie_vector.deserializer import (
    deserialize_movie_vector,
)
from apps.movies.infra.persistence.database.movie_vector.movie_vector import (
    MovieVectorRow,
)
from apps.movies.infra.persistence.database.movie_vector.serializer import (
    serialize_movie_vector,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMovieVectorsRepository(MovieVectorsRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_by_id(self, movie_id: UUID) -> MovieVector | None:
        stmt = select(MovieVectorRow).where(MovieVectorRow.movie_id == movie_id)
        movie_row = self._db.session.execute(stmt).scalar_one_or_none()
        return deserialize_movie_vector(movie_row) if movie_row else None

    def save(self, movie_vectors: list[MovieVector]) -> None:
        self._db.session.add_all([serialize_movie_vector(mv) for mv in movie_vectors])

    def delete(self) -> None:
        self._db.session.execute(delete(MovieVectorRow))
