from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from apps.reviews.core.ports.dto.review import ReviewDTO
from apps.reviews.core.ports.queries.reviews_query_service import ReviewsQueryService
from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.users.infra.persistence.database.user.user import UserRow


class PostgreSQLReviewsQueryService(ReviewsQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get(self, user_id: UUID, movie_id: UUID) -> ReviewDTO | None:
        stmt = (
            select(ReviewRow)
            .where(ReviewRow.user_id == user_id, ReviewRow.movie_id == movie_id)
            .options(joinedload(ReviewRow.user), joinedload(ReviewRow.movie))
        )
        with self._db.transaction():
            row = self._db.session.execute(stmt).scalar_one_or_none()
            return self._deserialize_review(row) if row else None

    def find_by_user_name(self, name: str) -> list[ReviewDTO]:
        stmt = (
            select(ReviewRow)
            .join(ReviewRow.user)
            .where(UserRow.user_name == name)
            .options(joinedload(ReviewRow.user), joinedload(ReviewRow.movie))
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [self._deserialize_review(review) for review in rows]

    @staticmethod
    def _deserialize_review(review: ReviewRow) -> ReviewDTO:
        return ReviewDTO(
            user_name=review.user.user_name,
            movie_name=review.movie.title,
            text=review.text,
            score=review.score,
        )
