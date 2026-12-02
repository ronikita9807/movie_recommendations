"""text_import: log of watchlist imports from text (Claude limit and cost)

Revision ID: e2c5a8d1f3b7
Revises: d9a4b6c2e8f1
Create Date: 2026-12-02 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e2c5a8d1f3b7"
down_revision = "d9a4b6c2e8f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A new table only: compatible with the previous release.
    op.create_table(
        "text_import",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("extractor", sa.String(), nullable=False),
        sa.Column("titles_count", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "extractor IN ('claude', 'lines')", name="ck_text_import_extractor"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_text_import_user_id_created_at",
        "text_import",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_text_import_user_id_created_at", table_name="text_import")
    op.drop_table("text_import")
