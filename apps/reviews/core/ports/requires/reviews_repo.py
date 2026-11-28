from typing import Protocol

from pydantic import UUID4

from apps.reviews.core.domain.review import Review


class ReviewsRepository(Protocol):
    def get(self, user_id: UUID4, movie_id: UUID4) -> Review | None: ...

    def add(self, review: Review) -> None:
        """Raise ObjectExistsException if the user already reviewed the movie,
        NotFoundError if the user or the movie does not exist."""
        ...

    def update(self, review: Review) -> None: ...

    def delete_one(self, user_id: UUID4, movie_id: UUID4) -> bool:
        """Delete the review; return False if there was nothing to delete."""
        ...

    def delete(self) -> None: ...
