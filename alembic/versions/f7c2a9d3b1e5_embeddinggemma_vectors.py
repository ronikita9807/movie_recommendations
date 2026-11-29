"""movie_vector: word2vec (300) -> embeddinggemma-300m (768) vectors

Vectors of different models are not comparable, so existing vectors are deleted:
recompute them with POST /update-movies-vectors after upgrading.

Revision ID: f7c2a9d3b1e5
Revises: e4b8d2f1a6c9
Create Date: 2026-11-29 12:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "f7c2a9d3b1e5"
down_revision = "e4b8d2f1a6c9"
branch_labels = None
depends_on = None


def _resize_vectors(dimensions: int) -> None:
    # The HNSW index is bound to the column type: drop it, empty the table
    # (old vectors cannot be converted), change the size, rebuild the index.
    op.execute("DROP INDEX IF EXISTS movie_vector_idx")
    op.execute("DELETE FROM movie_vector")
    op.execute(
        f"ALTER TABLE movie_vector ALTER COLUMN vector TYPE vector({dimensions})"
    )
    op.execute(
        "CREATE INDEX movie_vector_idx ON movie_vector "
        "USING hnsw (vector vector_cosine_ops)"
    )


def upgrade() -> None:
    _resize_vectors(768)


def downgrade() -> None:
    _resize_vectors(300)
