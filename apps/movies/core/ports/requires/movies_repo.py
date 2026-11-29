from typing import Protocol

from apps.movies.core.domain.movie import Movie


class MoviesRepository(Protocol):
    def has_any(self) -> bool: ...

    def save(self, movies: list[Movie]) -> None: ...

    def delete(self) -> None: ...
