from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import Index
from sqlalchemy.orm import Mapped, mapped_column

from apps.shared.infra.persistence.database.base import Base

VECTOR_DIMENSIONS = 300  # GoogleNews word2vec size, see migration 9c6bdcd74f4g


class MovieVectorRow(Base):
    __tablename__ = "movie_vector"
    __table_args__ = (
        # Declared here so that alembic autogenerate does not try to drop it.
        # Created in migration c05f93e34d27 with the default (L2) operator class.
        Index(
            "movie_vector_idx",
            "vector",
            postgresql_using="ivfflat",
            postgresql_with={"lists": 100},
        ),
    )

    movie_id: Mapped[UUID] = mapped_column(primary_key=True, index=True)
    # Nullable in the DB schema, but the application always writes a vector.
    # TODO: make it NOT NULL with a migration.
    vector: Mapped[list[float]] = mapped_column(
        Vector(VECTOR_DIMENSIONS), nullable=True
    )
