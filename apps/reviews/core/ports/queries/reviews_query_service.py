from typing import Protocol
from uuid import UUID

from apps.reviews.core.ports.dto.review import ReviewDTO


class ReviewsQueryService(Protocol):
    def get(self, user_id: UUID, movie_id: UUID) -> ReviewDTO | None: ...

    def find_by_user_name(self, name: str) -> list[ReviewDTO]: ...
