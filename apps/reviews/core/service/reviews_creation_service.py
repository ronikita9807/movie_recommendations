from apps.reviews.core.domain.review import Review
from apps.reviews.core.ports.commands.review import ReviewPublicCommand
from apps.reviews.core.ports.commands.review_delete_command import (
    ReviewDeletePublicCommand,
)
from apps.reviews.core.ports.requires.reviews_repo import ReviewsRepository
from apps.shared.core.exceptions import NotFoundError
from apps.shared.core.ports.transactions import TransactionManager


class ReviewsCreationService:
    def __init__(
        self,
        reviews_repo: ReviewsRepository,
        transactions: TransactionManager,
    ) -> None:
        self._reviews_repo = reviews_repo
        self._transactions = transactions

    def create_review(self, command: ReviewPublicCommand) -> None:
        review = Review(
            user_id=command.user_id,
            movie_id=command.movie_id,
            text=command.text,
            score=command.score,
        )
        with self._transactions.transaction():
            self._reviews_repo.add(review)

    def update_review(self, command: ReviewPublicCommand) -> None:
        with self._transactions.transaction():
            review = self._reviews_repo.get(command.user_id, command.movie_id)
            if review is None:
                raise NotFoundError("Review not found")
            review.text = command.text
            review.score = command.score
            self._reviews_repo.update(review)

    def delete_review(self, command: ReviewDeletePublicCommand) -> None:
        with self._transactions.transaction():
            deleted = self._reviews_repo.delete_one(
                user_id=command.user_id, movie_id=command.movie_id
            )
            if not deleted:
                raise NotFoundError("Review not found")

    def delete_reviews(self) -> None:
        with self._transactions.transaction():
            self._reviews_repo.delete()
