from collections.abc import Sequence
from uuid import UUID

from apps.reviews.core.domain.review import Review
from apps.reviews.core.ports.requires.reviews_repo import ReviewsRepository
from apps.shared.core.exceptions import NotFoundError
from apps.shared.core.ports.transactions import TransactionManager
from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry, WatchStatus
from apps.watchlists.core.ports.commands.watchlist import RatingPublicCommand
from apps.watchlists.core.ports.dto.text_import import WatchlistBulkAddedDTO
from apps.watchlists.core.ports.requires.watchlist_repo import WatchlistRepository


class WatchlistService:
    def __init__(
        self,
        watchlist_repo: WatchlistRepository,
        reviews_repo: ReviewsRepository,
        transactions: TransactionManager,
    ) -> None:
        self._watchlist = watchlist_repo
        self._reviews = reviews_repo
        self._transactions = transactions

    def set_status(self, user_id: UUID, movie_id: UUID, status: WatchStatus) -> None:
        """Add the movie to the list or change its status."""
        with self._transactions.transaction():
            self._set_status(user_id, movie_id, status)

    def add_many(
        self, user_id: UUID, movie_ids: Sequence[UUID], status: WatchStatus
    ) -> WatchlistBulkAddedDTO:
        """Add movies in one transaction (all or nothing); movies already in the
        list keep their status and are counted as skipped."""
        added = skipped = 0
        with self._transactions.transaction():
            for movie_id in dict.fromkeys(movie_ids):
                if self._watchlist.get(user_id, movie_id) is not None:
                    skipped += 1
                    continue
                self._watchlist.add(
                    WatchlistEntry(user_id=user_id, movie_id=movie_id, status=status)
                )
                added += 1
        return WatchlistBulkAddedDTO(added=added, skipped=skipped)

    def remove(self, user_id: UUID, movie_id: UUID) -> None:
        """Remove the movie from the list; the user's review is kept."""
        with self._transactions.transaction():
            if not self._watchlist.delete_one(user_id, movie_id):
                raise NotFoundError("Movie is not in the watchlist")

    def rate(self, user_id: UUID, movie_id: UUID, command: RatingPublicCommand) -> None:
        """Save the user's score (creating or updating their review) and mark
        the movie as watched: a rated movie has been seen."""
        with self._transactions.transaction():
            self._set_status(user_id, movie_id, WatchStatus.WATCHED)
            review = self._reviews.get(user_id, movie_id)
            if review is None:
                self._reviews.add(
                    Review(
                        user_id=user_id,
                        movie_id=movie_id,
                        score=command.score,
                        text=command.text,
                    )
                )
            else:
                review.score = command.score
                if command.text is not None:
                    review.text = command.text
                self._reviews.update(review)

    def _set_status(self, user_id: UUID, movie_id: UUID, status: WatchStatus) -> None:
        """Runs inside the caller's transaction."""
        entry = self._watchlist.get(user_id, movie_id)
        if entry is None:
            self._watchlist.add(
                WatchlistEntry(user_id=user_id, movie_id=movie_id, status=status)
            )
        else:
            entry.change_status(status)
            self._watchlist.update(entry)
