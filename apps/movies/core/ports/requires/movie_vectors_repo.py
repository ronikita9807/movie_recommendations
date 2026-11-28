from typing import Protocol

from apps.movies.core.domain.movie_vector import MovieVector


class MovieVectorsRepository(Protocol):
    def save(self, movie_vectors: list[MovieVector]) -> None:
        """Insert vectors; vectors of movies that already have one are skipped."""
        ...

    def delete(self) -> None: ...
