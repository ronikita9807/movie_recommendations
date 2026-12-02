from typing import Protocol
from uuid import UUID

from apps.movies.core.domain.movie_vector import MovieVector


class MovieVectorsRepository(Protocol):
    def save(self, movie_vectors: list[MovieVector]) -> None:
        """Insert vectors; vectors of movies that already have one are skipped."""
        ...

    def delete(self) -> None: ...

    def delete_many(self, movie_ids: list[UUID]) -> None:
        """Drop these movies' vectors (their text changed): the next
        vectorization run computes them again."""
        ...
