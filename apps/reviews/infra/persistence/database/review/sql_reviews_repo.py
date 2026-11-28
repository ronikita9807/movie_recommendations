from pydantic import UUID4
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from apps.reviews.core.domain.review import Review
from apps.reviews.core.ports.requires.reviews_repo import ReviewsRepository
from apps.reviews.infra.persistence.database.review.deserializer import (
    deserialize_review,
)
from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.reviews.infra.persistence.database.review.serializer import serialize_review
from apps.shared.core.exceptions import NotFoundError, ObjectExistsException
from apps.shared.infra.persistence.database.errors import (
    FOREIGN_KEY_VIOLATION,
    UNIQUE_VIOLATION,
    is_violation,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager


class PostgreSQLReviewsRepository(ReviewsRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get(self, user_id: UUID4, movie_id: UUID4) -> Review | None:
        row = self._get_row(user_id, movie_id)
        return deserialize_review(row) if row else None

    def add(self, review: Review) -> None:
        self._db.session.add(serialize_review(review))
        try:
            # Flush now so constraint violations surface as domain errors here.
            self._db.session.flush()
        except IntegrityError as error:
            if is_violation(error, UNIQUE_VIOLATION):
                raise ObjectExistsException(
                    "Review already exists for this user and movie"
                ) from error
            if is_violation(error, FOREIGN_KEY_VIOLATION):
                raise NotFoundError("User or movie not found") from error
            raise

    def update(self, review: Review) -> None:
        row = self._get_row(review.user_id, review.movie_id)
        if row is None:
            raise NotFoundError("Review not found")
        row.text = review.text
        row.score = review.score

    def delete_one(self, user_id: UUID4, movie_id: UUID4) -> bool:
        stmt = (
            delete(ReviewRow)
            .where(ReviewRow.user_id == user_id, ReviewRow.movie_id == movie_id)
            .returning(ReviewRow.id)
        )
        return self._db.session.execute(stmt).first() is not None

    def delete(self) -> None:
        self._db.session.execute(delete(ReviewRow))

    def _get_row(self, user_id: UUID4, movie_id: UUID4) -> ReviewRow | None:
        stmt = select(ReviewRow).where(
            ReviewRow.user_id == user_id, ReviewRow.movie_id == movie_id
        )
        return self._db.session.execute(stmt).scalar_one_or_none()
