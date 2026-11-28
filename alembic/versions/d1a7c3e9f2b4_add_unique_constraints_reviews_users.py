"""add unique constraints on reviews (user, movie) and users.user_name

Revision ID: d1a7c3e9f2b4
Revises: b933552635f9
Create Date: 2026-11-28 22:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "d1a7c3e9f2b4"
down_revision = "b933552635f9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Before this migration nothing prevented duplicate reviews for the same
    # user and movie. Keep one row per pair (the physically last one): rows have
    # no timestamp, so there is no better way to pick the "latest" review.
    op.execute(
        """
        DELETE FROM reviews r
        USING reviews d
        WHERE r.user_id = d.user_id
          AND r.movie_id = d.movie_id
          AND r.ctid < d.ctid
        """
    )
    op.create_unique_constraint(
        "uq_reviews_user_id_movie_id", "reviews", ["user_id", "movie_id"]
    )
    # Duplicate user names are not removed automatically (that would delete
    # users and cascade to their reviews): if they exist, this fails and they
    # must be resolved manually.
    op.create_unique_constraint("uq_users_user_name", "users", ["user_name"])


def downgrade() -> None:
    op.drop_constraint("uq_users_user_name", "users", type_="unique")
    op.drop_constraint("uq_reviews_user_id_movie_id", "reviews", type_="unique")
