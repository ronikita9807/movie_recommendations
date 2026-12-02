from typing import Protocol
from uuid import UUID

from apps.movies.core.domain.movie import Movie, TitleKind


class MoviesRepository(Protocol):
    def lock_catalog(self) -> None:
        """Block other catalog loads/deletes until the current transaction ends."""
        ...

    def has_any(self) -> bool: ...

    def save(self, movies: list[Movie]) -> None: ...

    def update(self, movies: list[Movie]) -> None:
        """Overwrite the stored titles with these (matched by movie_id)."""
        ...

    def get_many(self, movie_ids: list[UUID]) -> list[Movie]: ...

    def get_by_tmdb_ids(self, kind: TitleKind, tmdb_ids: list[int]) -> list[Movie]: ...

    def existing_tmdb_ids(self, kind: TitleKind, tmdb_ids: list[int]) -> set[int]:
        """Which of `tmdb_ids` are already in the catalog."""
        ...

    def least_recently_synced(self, limit: int) -> list[tuple[TitleKind, int]]:
        """(kind, tmdb_id) of TMDB titles synced longest ago, oldest first."""
        ...

    def unlinked_title_keys(self) -> list[tuple[UUID, str, int]]:
        """(movie_id, title, release_year) of movies not linked to TMDB yet."""
        ...

    def delete(self) -> None: ...
