"""movie_vector FK + HNSW cosine index, NOT NULL columns, drop redundant indexes

Revision ID: e4b8d2f1a6c9
Revises: d1a7c3e9f2b4
Create Date: 2026-11-28 23:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "e4b8d2f1a6c9"
down_revision = "d1a7c3e9f2b4"
branch_labels = None
depends_on = None

# Columns the application always fills; NULLs here would break domain models.
NOT_NULL_COLUMNS = {
    "movie": [
        "release_year",
        "title",
        "origin",
        "director",
        "cast",
        "genre",
        "wiki_page",
        "plot",
    ],
    "users": ["name", "surname", "user_name", "email"],
    "reviews": ["text"],
    "movie_vector": ["vector"],
}

# Plain indexes on primary key columns: the PK index already covers them.
REDUNDANT_PK_INDEXES = {
    "ix_movie_movie_id": ("movie", "movie_id"),
    "ix_movie_vector_movie_id": ("movie_vector", "movie_id"),
    "ix_users_user_id": ("users", "user_id"),
    "ix_reviews_id": ("reviews", "id"),
}


def upgrade() -> None:
    # 1. Vectors of deleted movies were left behind (no FK): remove them,
    #    then let the DB keep the tables consistent.
    op.execute(
        """
        DELETE FROM movie_vector mv
        WHERE NOT EXISTS (SELECT 1 FROM movie m WHERE m.movie_id = mv.movie_id)
        """
    )
    op.create_foreign_key(
        "fk_movie_vector_movie_id_movie",
        "movie_vector",
        "movie",
        ["movie_id"],
        ["movie_id"],
        ondelete="CASCADE",
    )

    # 2. The search orders by cosine distance (<=>), but the ivfflat index used
    #    the default L2 operator class, so it was never used. HNSW also does not
    #    depend on the data present at build time (ivfflat built on an empty
    #    table has poor recall).
    op.execute("DROP INDEX IF EXISTS movie_vector_idx")
    op.execute(
        "CREATE INDEX movie_vector_idx ON movie_vector "
        "USING hnsw (vector vector_cosine_ops)"
    )

    # 3. Fails with "column contains null values" if such rows exist:
    #    fix the data first, there is no safe automatic default.
    for table, columns in NOT_NULL_COLUMNS.items():
        for column in columns:
            op.alter_column(table, column, nullable=False)

    for index_name, (table, _) in REDUNDANT_PK_INDEXES.items():
        op.drop_index(index_name, table_name=table)


def downgrade() -> None:
    for index_name, (table, column) in REDUNDANT_PK_INDEXES.items():
        op.create_index(index_name, table, [column], unique=False)

    for table, columns in NOT_NULL_COLUMNS.items():
        for column in columns:
            op.alter_column(table, column, nullable=True)

    op.execute("DROP INDEX IF EXISTS movie_vector_idx")
    op.execute(
        "CREATE INDEX movie_vector_idx ON movie_vector "
        "USING ivfflat (vector) WITH (lists = 100)"
    )

    op.drop_constraint(
        "fk_movie_vector_movie_id_movie", "movie_vector", type_="foreignkey"
    )
