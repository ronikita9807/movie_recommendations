"""movie.title trigram index for substring search

Revision ID: b4e6f8a1c3d5
Revises: a3d5e7f9b2c4
Create Date: 2026-11-29 19:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "b4e6f8a1c3d5"
down_revision = "a3d5e7f9b2c4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # pg_trgm ships with PostgreSQL (contrib), it is in the pgvector image.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX ix_movie_title_trgm ON movie USING gin (title gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_movie_title_trgm")
    # The extension is left installed: other objects may depend on it.
