"""TMDB catalog: movies and series, TMDB fields, Russian titles

Revision ID: d9a4b6c2e8f1
Revises: c8f1d2e3a4b5
Create Date: 2026-11-30 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "d9a4b6c2e8f1"
down_revision = "c8f1d2e3a4b5"
branch_labels = None
depends_on = None

# CSV-only fields: titles imported from TMDB alone do not have them.
CSV_COLUMNS = ("origin", "director", "cast", "genre", "wiki_page", "plot")


def upgrade() -> None:
    # Expand only: the previous release keeps working (it never reads the new
    # columns and always writes the relaxed ones). A constant server default
    # makes the NOT NULL column instant on PostgreSQL 11+, no table rewrite.
    op.add_column(
        "movie",
        sa.Column("kind", sa.String(), server_default="movie", nullable=False),
    )
    op.create_check_constraint("ck_movie_kind", "movie", "kind IN ('movie', 'series')")
    op.add_column("movie", sa.Column("tmdb_id", sa.Integer(), nullable=True))
    op.add_column("movie", sa.Column("imdb_id", sa.String(), nullable=True))
    op.add_column("movie", sa.Column("title_ru", sa.String(), nullable=True))
    op.add_column("movie", sa.Column("overview_ru", sa.String(), nullable=True))
    op.add_column("movie", sa.Column("tmdb_rating", sa.Double(), nullable=True))
    op.add_column("movie", sa.Column("tmdb_votes", sa.Integer(), nullable=True))
    op.add_column("movie", sa.Column("seasons_count", sa.Integer(), nullable=True))
    op.add_column(
        "movie",
        sa.Column("tmdb_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    for column in CSV_COLUMNS:
        op.alter_column("movie", column, existing_type=sa.String(), nullable=True)
    op.create_unique_constraint("uq_movie_kind_tmdb_id", "movie", ["kind", "tmdb_id"])
    op.create_index(
        "ix_movie_title_ru_trgm",
        "movie",
        ["title_ru"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"title_ru": "gin_trgm_ops"},
    )


def downgrade() -> None:
    # Series and TMDB-only titles cannot be represented in the old schema
    # (no kind, required CSV fields): they are deleted with their reviews,
    # watchlist entries and vectors (ON DELETE CASCADE).
    op.execute("DELETE FROM movie WHERE kind <> 'movie' OR wiki_page IS NULL")
    op.drop_index("ix_movie_title_ru_trgm", table_name="movie")
    op.drop_constraint("uq_movie_kind_tmdb_id", "movie", type_="unique")
    for column in CSV_COLUMNS:
        op.execute(f'UPDATE movie SET "{column}" = \'\' WHERE "{column}" IS NULL')
        op.alter_column("movie", column, existing_type=sa.String(), nullable=False)
    for column in (
        "tmdb_synced_at",
        "seasons_count",
        "tmdb_votes",
        "tmdb_rating",
        "overview_ru",
        "title_ru",
        "imdb_id",
        "tmdb_id",
    ):
        op.drop_column("movie", column)
    op.drop_constraint("ck_movie_kind", "movie", type_="check")
    op.drop_column("movie", "kind")
