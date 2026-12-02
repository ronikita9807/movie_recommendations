from collections.abc import Iterator, Sequence
from typing import Protocol

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.dto.catalog_title import CatalogTitle


class CatalogSourceUnavailableError(Exception):
    """The external catalog cannot be reached or answers with errors."""


class CatalogSource(Protocol):
    """External movie/series catalog (TMDB in production).

    Methods raise CatalogSourceUnavailableError when the catalog is down."""

    def popular_ids(self, kind: TitleKind, limit: int) -> list[int]:
        """Ids of the `limit` most popular titles of this kind, most popular first."""
        ...

    def fetch_titles(
        self, kind: TitleKind, tmdb_ids: Sequence[int]
    ) -> Iterator[CatalogTitle]:
        """Details of the titles; ids that no longer exist or have no release
        date are skipped. Order is not guaranteed."""
        ...

    def search(
        self, queries: Sequence[str], per_query: int
    ) -> list[tuple[TitleKind, int]]:
        """(kind, id) of titles matching each query (any language, also
        translated titles): up to `per_query` best per query, without repeats."""
        ...
