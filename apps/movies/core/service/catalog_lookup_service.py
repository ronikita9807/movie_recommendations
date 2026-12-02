import logging
import threading
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.requires.catalog_source import (
    CatalogSource,
    CatalogSourceUnavailableError,
)
from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.core.service.catalog_import_service import CatalogImportService
from apps.shared.core.ports.transactions import TransactionManager

logger = logging.getLogger(__name__)

# Best search results taken per query: the title looked for is almost always
# among them, and each one costs a details request.
RESULTS_PER_QUERY = 3
# A query is sent to the external catalog once a day at most: "more results"
# pages and repeated searches do not call it again.
LOOKUP_TTL = timedelta(hours=24)


class CatalogLookupService:
    """Adds titles from the external catalog (TMDB) when a user looks for one
    that is not in ours: the initial import has only the most popular ones."""

    def __init__(
        self,
        catalog_source: CatalogSource,
        movies_repo: MoviesRepository,
        catalog_import_service: CatalogImportService,
        transactions: TransactionManager,
        on_titles_added: Callable[[], object],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = catalog_source
        self._movies = movies_repo
        self._import = catalog_import_service
        self._transactions = transactions
        # Starts vectorization of the new titles (in the background).
        self._on_titles_added = on_titles_added
        self._clock = clock
        self._looked_up: dict[str, datetime] = {}
        # One lookup at a time: two concurrent imports of the same title would
        # both insert it and one would fail on the unique TMDB id.
        self._lock = threading.Lock()

    def lookup(self, queries: Sequence[str]) -> int:
        """Search the external catalog and add the found titles we do not have.

        Return how many titles were added. Best effort: if the catalog is
        down, nothing is added and the caller works with what we have."""
        with self._lock:
            now = self._clock()
            self._forget_older_than(now - LOOKUP_TTL)
            # One query per text ignoring case; the first spelling is sent.
            unique = {q.strip().casefold(): q.strip() for q in reversed(queries)}
            fresh = [
                query
                for key, query in reversed(unique.items())
                if query and key not in self._looked_up
            ]
            if not fresh:
                return 0
            try:
                added = self._add_found(fresh)
            except CatalogSourceUnavailableError:
                logger.warning("Catalog lookup failed", exc_info=True)
                return 0
            for query in fresh:
                self._looked_up[query.casefold()] = now
        if added:
            logger.info("Catalog lookup %r: %d titles added", fresh[:5], added)
            self._on_titles_added()
        return added

    def _add_found(self, queries: list[str]) -> int:
        by_kind: dict[TitleKind, list[int]] = defaultdict(list)
        for kind, tmdb_id in self._source.search(queries, RESULTS_PER_QUERY):
            by_kind[kind].append(tmdb_id)
        added = 0
        for kind, tmdb_ids in by_kind.items():
            with self._transactions.transaction():
                known = {
                    movie.tmdb_id
                    for movie in self._movies.get_by_tmdb_ids(kind, tmdb_ids)
                }
            new_ids = [tmdb_id for tmdb_id in tmdb_ids if tmdb_id not in known]
            if new_ids:
                stats = self._import.import_titles(kind, new_ids)
                added += stats.created + stats.linked
        return added

    def _forget_older_than(self, moment: datetime) -> None:
        for query in [q for q, at in self._looked_up.items() if at < moment]:
            del self._looked_up[query]
