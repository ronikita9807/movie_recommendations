"""telegram accounts and watchlists; optional user surname/email and review text

Revision ID: c8f1d2e3a4b5
Revises: b4e6f8a1c3d5
Create Date: 2026-11-30 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c8f1d2e3a4b5"
down_revision = "b4e6f8a1c3d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Users who come from Telegram have no surname or email; bot ratings have
    # no text. Relaxing NOT NULL is compatible with the previous release.
    op.alter_column("users", "surname", existing_type=sa.String(), nullable=True)
    op.alter_column("users", "email", existing_type=sa.String(), nullable=True)
    op.alter_column("reviews", "text", existing_type=sa.String(), nullable=True)

    op.create_table(
        "telegram_account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("telegram_username", sa.String(), nullable=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "telegram_username IS NOT NULL OR telegram_id IS NOT NULL",
            name="ck_telegram_account_has_identifier",
        ),
        sa.CheckConstraint(
            "(telegram_id IS NULL) = (user_id IS NULL)"
            " AND (telegram_id IS NULL) = (linked_at IS NULL)",
            name="ck_telegram_account_linked_together",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "telegram_username", name="uq_telegram_account_telegram_username"
        ),
        sa.UniqueConstraint("telegram_id", name="uq_telegram_account_telegram_id"),
        sa.UniqueConstraint("user_id", name="uq_telegram_account_user_id"),
    )

    op.create_table(
        "watchlist_entry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("movie_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('planned', 'watching', 'watched')",
            name="ck_watchlist_entry_status",
        ),
        sa.ForeignKeyConstraint(["movie_id"], ["movie.movie_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "movie_id", name="uq_watchlist_entry_user_id_movie_id"
        ),
    )
    op.create_index(
        "ix_watchlist_entry_movie_id", "watchlist_entry", ["movie_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_watchlist_entry_movie_id", table_name="watchlist_entry")
    op.drop_table("watchlist_entry")
    op.drop_table("telegram_account")

    # Restore NOT NULL: values written since the upgrade may be NULL.
    op.execute("UPDATE reviews SET text = '' WHERE text IS NULL")
    op.execute("UPDATE users SET email = '' WHERE email IS NULL")
    op.execute("UPDATE users SET surname = '' WHERE surname IS NULL")
    op.alter_column("reviews", "text", existing_type=sa.String(), nullable=False)
    op.alter_column("users", "email", existing_type=sa.String(), nullable=False)
    op.alter_column("users", "surname", existing_type=sa.String(), nullable=False)
