from typing import Protocol
from uuid import UUID

from apps.movies.core.ports.dto.movie import MovieDTO, MovieShortDTO


class MoviesQueryService(Protocol):
    def get_movies_by_ids(self, movie_ids: list[UUID]) -> list[MovieDTO]: ...

    def get_movies_without_vectors(self) -> list[MovieShortDTO]: ...

    def find_by_name(self, name: str, limit: int) -> list[MovieDTO]:
        """Movies whose title contains `name` (case-insensitive): exact title
        first, then titles starting with it, then the rest; alphabetically."""
        ...
