from uuid import uuid4

import pytest

from apps.reviews.core.domain.review import Review
from apps.shared.core.exceptions import NotFoundError
from apps.tests.fakes import (
    FakeTransactionManager,
    InMemoryReviewsRepository,
    InMemoryWatchlistRepository,
)
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.commands.watchlist import RatingPublicCommand
from apps.watchlists.core.service.watchlist_service import WatchlistService

USER_ID = uuid4()
MOVIE_ID = uuid4()


def _service() -> tuple[
    WatchlistService, InMemoryWatchlistRepository, InMemoryReviewsRepository
]:
    transactions = FakeTransactionManager()
    watchlist = InMemoryWatchlistRepository(transactions)
    reviews = InMemoryReviewsRepository(transactions)
    service = WatchlistService(
        watchlist_repo=watchlist, reviews_repo=reviews, transactions=transactions
    )
    return service, watchlist, reviews


def test_set_status_new_movie_adds_entry() -> None:
    service, watchlist, _ = _service()

    service.set_status(USER_ID, MOVIE_ID, WatchStatus.PLANNED)

    assert watchlist.entries[(USER_ID, MOVIE_ID)].status is WatchStatus.PLANNED


def test_set_status_existing_entry_changes_status_and_updated_at() -> None:
    service, watchlist, _ = _service()
    service.set_status(USER_ID, MOVIE_ID, WatchStatus.PLANNED)
    before = watchlist.entries[(USER_ID, MOVIE_ID)]

    service.set_status(USER_ID, MOVIE_ID, WatchStatus.WATCHING)

    after = watchlist.entries[(USER_ID, MOVIE_ID)]
    assert after.status is WatchStatus.WATCHING
    assert (after.added_at, after.id) == (before.added_at, before.id)
    assert after.updated_at >= before.updated_at


def test_remove_missing_raises_not_found() -> None:
    service, _, _ = _service()

    with pytest.raises(NotFoundError):
        service.remove(USER_ID, MOVIE_ID)


def test_rate_new_movie_adds_watched_entry_and_review_without_text() -> None:
    service, watchlist, reviews = _service()

    service.rate(USER_ID, MOVIE_ID, RatingPublicCommand(score=8))

    assert watchlist.entries[(USER_ID, MOVIE_ID)].status is WatchStatus.WATCHED
    review = reviews.reviews[(USER_ID, MOVIE_ID)]
    assert (review.score, review.text) == (8, None)


def test_rate_existing_review_changes_score_and_keeps_text() -> None:
    service, watchlist, reviews = _service()
    service.set_status(USER_ID, MOVIE_ID, WatchStatus.PLANNED)
    reviews.reviews[(USER_ID, MOVIE_ID)] = Review(
        user_id=USER_ID, movie_id=MOVIE_ID, text="Long", score=5
    )

    service.rate(USER_ID, MOVIE_ID, RatingPublicCommand(score=9))

    review = reviews.reviews[(USER_ID, MOVIE_ID)]
    assert (review.score, review.text) == (9, "Long")
    assert watchlist.entries[(USER_ID, MOVIE_ID)].status is WatchStatus.WATCHED
