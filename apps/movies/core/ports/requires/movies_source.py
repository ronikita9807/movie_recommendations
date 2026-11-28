from typing import Protocol

from apps.movies.core.domain.movie import Movie


class MoviesSource(Protocol):
    """Source of the movies catalog to load (the CSV dataset in production)."""

    def get_movies_data(self) -> list[Movie]: ...
