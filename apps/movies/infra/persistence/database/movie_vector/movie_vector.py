from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from apps.movies.infra.embeddings.fastembed_vectorizer import DIMENSIONS
from apps.shared.infra.persistence.database.base import Base

# Must match the column in the latest migration (alembic check / tests verify it).
VECTOR_DIMENSIONS = DIMENSIONS


class MovieVectorRow(Base):
    __tablename__ = "movie_vector"
    __table_args__ = (
        # HNSW with the cosine operator class: matches `ORDER BY vector <=> ...`
        # in PostgreSQLMovieVectorsQueryService (requires pgvector >= 0.5).
        Index(
            "movie_vector_idx",
            "vector",
            postgresql_using="hnsw",
            postgresql_ops={"vector": "vector_cosine_ops"},
        ),
    )

    movie_id: Mapped[UUID] = mapped_column(
        ForeignKey("movie.movie_id", ondelete="CASCADE"), primary_key=True
    )
    vector: Mapped[list[float]] = mapped_column(Vector(VECTOR_DIMENSIONS))
