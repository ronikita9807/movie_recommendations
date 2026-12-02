import logging
from collections import defaultdict
from dataclasses import dataclass, field

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.requires.catalog_source import CatalogSource
from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.core.service.catalog_import_service import (
    CatalogImportService,
    ImportStats,
)
from apps.shared.core.ports.transactions import TransactionManager

logger = logging.getLogger(__name__)


@dataclass
class SyncReport:
    # Titles that entered the popular lists and were not in the catalog yet
    added: dict[TitleKind, ImportStats] = field(default_factory=dict)
    # Titles synced longest ago, fetched again
    refreshed: ImportStats = field(default_factory=ImportStats)

    @property
    def revectorize(self) -> int:
        return self.refreshed.revectorize + sum(
            s.revectorize for s in self.added.values()
        )

    def __str__(self) -> str:
        added = ", ".join(
            f"{kind}: {s.created} new, {s.linked} linked"
            for kind, s in self.added.items()
        )
        return (
            f"added [{added}]; refreshed {self.refreshed.updated}; "
            f"vectors to recompute {self.revectorize}"
        )


class CatalogSyncService:
    """Keeps the catalog current; run nightly by the worker.

    1. Titles that entered the most popular ones are added.
    2. The titles synced longest ago are fetched again: over a couple of weeks
       every TMDB title is refreshed (TMDB terms: cached data must not be older
       than 6 months), and changed overviews drop their search vectors.
    """

    def __init__(
        self,
        catalog_source: CatalogSource,
        movies_repo: MoviesRepository,
        catalog_import_service: CatalogImportService,
        transactions: TransactionManager,
    ) -> None:
        self._source = catalog_source
        self._movies = movies_repo
        self._import = catalog_import_service
        self._transactions = transactions

    def sync(self, popular: dict[TitleKind, int], refresh: int) -> SyncReport:
        report = SyncReport()
        for kind, limit in popular.items():
            tmdb_ids = self._source.popular_ids(kind, limit)
            with self._transactions.transaction():
                known = self._movies.existing_tmdb_ids(kind, tmdb_ids)
            new_ids = [tmdb_id for tmdb_id in tmdb_ids if tmdb_id not in known]
            report.added[kind] = self._import.import_titles(kind, new_ids)
            logger.info("Catalog sync: %s %s", kind, report.added[kind])
        with self._transactions.transaction():
            oldest = self._movies.least_recently_synced(refresh)
        by_kind: dict[TitleKind, list[int]] = defaultdict(list)
        for kind, tmdb_id in oldest:
            by_kind[kind].append(tmdb_id)
        for kind, tmdb_ids in by_kind.items():
            stats = self._import.import_titles(kind, tmdb_ids)
            report.refreshed.updated += stats.updated
            report.refreshed.revectorize += stats.revectorize
        return report
