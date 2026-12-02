from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert

from apps.movies.core.domain.movie_vector import MovieVector
from apps.movies.core.ports.requires.movie_vectors_repo import MovieVectorsRepository
from apps.movies.infra.persistence.database.movie_vector.movie_vector import (
    MovieVectorRow,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMovieVectorsRepository(MovieVectorsRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def save(self, movie_vectors: list[MovieVector]) -> None:
        if not movie_vectors:
            return
        # ON CONFLICT DO NOTHING keeps repeated or concurrent runs idempotent.
        stmt = (
            insert(MovieVectorRow)
            .values(
                [{"movie_id": mv.movie_id, "vector": mv.vector} for mv in movie_vectors]
            )
            .on_conflict_do_nothing(index_elements=[MovieVectorRow.movie_id])
        )
        self._db.session.execute(stmt)

    def delete(self) -> None:
        self._db.session.execute(delete(MovieVectorRow))

    def delete_many(self, movie_ids: list[UUID]) -> None:
        if movie_ids:
            self._db.session.execute(
                delete(MovieVectorRow).where(MovieVectorRow.movie_id.in_(movie_ids))
            )
