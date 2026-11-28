from pydantic import UUID4
from sqlalchemy import delete, select

from apps.reviews.core.domain.review import Review
from apps.reviews.core.ports.comands.review import ReviewPublicCommand
from apps.reviews.core.ports.requires.reviews_repo import ReviewsRepository
from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.reviews.infra.persistence.database.review.serializer import serialize_review
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLReviewsRepository(ReviewsRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def save(self, review: Review) -> None:
        self._db.session.add(serialize_review(review))

    def update(self, command: ReviewPublicCommand) -> None:
        stmt = select(ReviewRow).where(
            ReviewRow.movie_id == command.movie_id,
            ReviewRow.user_id == command.user_id,
        )
        existing = self._db.session.execute(stmt).scalar_one_or_none()
        if not existing:
            return
        # The row is attached to the session: changes are flushed on commit.
        existing.text = command.text
        existing.score = command.score

    def delete_by_id(self, movie_id: UUID4, user_id: UUID4) -> None:
        stmt = delete(ReviewRow).where(
            ReviewRow.movie_id == movie_id,
            ReviewRow.user_id == user_id,
        )
        self._db.session.execute(stmt)

    def delete(self) -> None:
        self._db.session.execute(delete(ReviewRow))
