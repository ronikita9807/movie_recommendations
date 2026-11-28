from uuid import UUID, uuid4

import pytest

from apps.reviews.core.ports.commands.review import ReviewPublicCommand
from apps.reviews.core.ports.commands.review_delete_command import (
    ReviewDeletePublicCommand,
)
from apps.reviews.core.service.reviews_creation_service import ReviewsCreationService
from apps.shared.core.exceptions import NotFoundError
from apps.tests.fakes import FakeTransactionManager, InMemoryReviewsRepository

USER_ID = uuid4()
MOVIE_ID = uuid4()


def _command(text: str = "Great", score: int = 9, movie_id: UUID = MOVIE_ID):
    return ReviewPublicCommand(
        user_id=USER_ID, movie_id=movie_id, text=text, score=score
    )


def _service() -> tuple[ReviewsCreationService, InMemoryReviewsRepository]:
    transactions = FakeTransactionManager()
    repo = InMemoryReviewsRepository(transactions)
    return ReviewsCreationService(reviews_repo=repo, transactions=transactions), repo


def test_update_review_existing_replaces_text_and_score() -> None:
    service, repo = _service()
    service.create_review(_command())

    service.update_review(_command(text="Edited", score=7))

    review = repo.reviews[(USER_ID, MOVIE_ID)]
    assert (review.text, review.score) == ("Edited", 7)


def test_update_review_missing_raises_not_found() -> None:
    service, _ = _service()

    with pytest.raises(NotFoundError):
        service.update_review(_command())


def test_delete_review_missing_raises_not_found() -> None:
    service, _ = _service()

    with pytest.raises(NotFoundError):
        service.delete_review(
            ReviewDeletePublicCommand(user_id=USER_ID, movie_id=MOVIE_ID)
        )
