from uuid import UUID

from sqlalchemy import text

from apps.movies.core.ports.dto.vectorization import VectorizationProgress
from apps.movies.core.ports.queries.movie_vectors_query_service import (
    MovieVectorsQueryService,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager

# Candidate list size of the HNSW search (pgvector default: 40). With 768-dim
# vectors the default found only 85% of the true top 10 on this dataset;
# 400 finds 99% and still takes a few ms (the query embedding takes ~20 ms).
HNSW_EF_SEARCH = 400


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
            # SET LOCAL: only for this transaction, the pooled connection is
            # not left with a changed setting.
            self._db.session.execute(
                text(f"SET LOCAL hnsw.ef_search = {HNSW_EF_SEARCH}")
            )
            result = self._db.session.execute(
                stmt, {"query_vector": query_vector, "limit": limit}
            )
            return [row.movie_id for row in result]

    def get_progress(self) -> VectorizationProgress:
        stmt = text(
            """
            SELECT (SELECT count(*) FROM movie
                    WHERE plot IS NOT NULL AND plot <> '') AS total,
                   (SELECT count(*) FROM movie_vector) AS vectorized
            """
        )
        with self._db.transaction():
            row = self._db.session.execute(stmt).one()
            return VectorizationProgress(
                total_movies=row.total, vectorized_movies=row.vectorized
            )
