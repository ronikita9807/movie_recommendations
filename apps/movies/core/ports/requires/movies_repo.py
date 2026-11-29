from typing import Protocol

from apps.movies.core.domain.movie import Movie


class MoviesRepository(Protocol):
    def lock_catalog(self) -> None:
        """Block other catalog loads/deletes until the current transaction ends."""
        ...

    def has_any(self) -> bool: ...

    def save(self, movies: list[Movie]) -> None: ...

    def delete(self) -> None: ...
