from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy.orm import Mapped, mapped_column

from apps.shared.infra.persistence.database.base import Base

VECTOR_DIMENSIONS = 300  # GoogleNews word2vec size, see migration 9c6bdcd74f4g


class MovieVectorRow(Base):
    __tablename__ = "movie_vector"

    movie_id: Mapped[UUID] = mapped_column(primary_key=True, index=True)
    vector: Mapped[list[float]] = mapped_column(Vector(VECTOR_DIMENSIONS))
