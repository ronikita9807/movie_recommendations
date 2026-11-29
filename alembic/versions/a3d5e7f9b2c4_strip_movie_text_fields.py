"""movie: strip surrounding whitespace from text fields

The dataset has stray spaces, NBSPs and \\r\\n around hundreds of values
(" Cast Away"); the loader strips them now, this cleans movies loaded before.

Revision ID: a3d5e7f9b2c4
Revises: f7c2a9d3b1e5
Create Date: 2026-11-29 18:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "a3d5e7f9b2c4"
down_revision = "f7c2a9d3b1e5"
branch_labels = None
depends_on = None

TEXT_COLUMNS = ["title", "origin", "director", "cast", "genre", "wiki_page", "plot"]
# Whitespace incl. NBSP (U+00A0), like Python's str.strip()
EDGES = r"'^[\s ]+|[\s ]+$'"


def upgrade() -> None:
    for column in TEXT_COLUMNS:
        op.execute(
            f'UPDATE movie SET "{column}" = regexp_replace("{column}", {EDGES}, '
            f"'', 'g') WHERE \"{column}\" ~ {EDGES}"
        )


def downgrade() -> None:
    # The original whitespace is not kept; nothing to restore.
    pass
