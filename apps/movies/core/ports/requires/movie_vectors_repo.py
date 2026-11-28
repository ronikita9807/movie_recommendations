from typing import Protocol
from uuid import UUID

from apps.movies.core.domain.movie_vector import MovieVector


class MovieVectorsRepository(Protocol):
    def get_by_id(self, movie_id: UUID) -> MovieVector | None: ...

    def save(self, movie_vectors: list[MovieVector]) -> None:
        """Insert vectors; vectors of movies that already have one are skipped."""
        ...

    def delete(self): ...
