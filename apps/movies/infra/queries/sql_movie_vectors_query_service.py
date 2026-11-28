from uuid import UUID

from sqlalchemy import text

from apps.movies.core.ports.queries.movie_vectors_query_service import (
    MovieVectorsQueryService,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLMovieVectorsQueryService(MovieVectorsQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_movies_by_embeddings(
        self, vector: list[float], limit: int = 10
    ) -> list[UUID]:
        query_vector = "[" + ", ".join(map(str, vector)) + "]"
        stmt = text(
            """
            SELECT movie_id
            FROM movie_vector
            ORDER BY vector <=> CAST(:query_vector AS vector)
            LIMIT :limit
            """
        )
        with self._db.transaction():
            result = self._db.session.execute(
                stmt, {"query_vector": query_vector, "limit": limit}
            )
            return [row.movie_id for row in result]
