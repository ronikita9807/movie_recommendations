from collections.abc import Collection
from typing import Protocol
from uuid import UUID

from apps.watchlists.core.ports.dto.text_import import TitleCandidateDTO


class TitleMatchQueryService(Protocol):
    def find_candidates(self, title: str, limit: int) -> list[TitleCandidateDTO]:
        """Catalog titles (original or Russian) equal to `title` ignoring case,
        or similar to it; most similar first, then the most popular."""
        ...

    def movie_ids_in_watchlist(
        self, user_id: UUID, movie_ids: Collection[UUID]
    ) -> set[UUID]:
        """Which of `movie_ids` are already in the user's list."""
        ...
