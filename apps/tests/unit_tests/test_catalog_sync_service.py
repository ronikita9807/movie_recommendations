from datetime import UTC, datetime, timedelta

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.service.catalog_import_service import CatalogImportService
from apps.movies.core.service.catalog_sync_service import CatalogSyncService
from apps.tests.fakes import (
    FakeCatalogSource,
    FakeTransactionManager,
    InMemoryMoviesRepository,
    InMemoryMovieVectorsRepository,
    catalog_title,
)

HEAT = catalog_title(1, "Heat", 1995)
ALIEN = catalog_title(2, "Alien", 1979)
DARK = catalog_title(3, "Dark", 2017, kind=TitleKind.SERIES)


def _sync() -> tuple[
    CatalogSyncService,
    FakeCatalogSource,
    InMemoryMoviesRepository,
    InMemoryMovieVectorsRepository,
]:
    transactions = FakeTransactionManager()
    movies = InMemoryMoviesRepository(transactions)
    vectors = InMemoryMovieVectorsRepository(transactions)
    source = FakeCatalogSource([HEAT, DARK])
    importer = CatalogImportService(source, movies, vectors, transactions)
    return (
        CatalogSyncService(source, movies, importer, transactions),
        source,
        movies,
        vectors,
    )


def test_sync_adds_titles_that_became_popular() -> None:
    service, source, movies, _ = _sync()
    service.sync({TitleKind.MOVIE: 10, TitleKind.SERIES: 10}, refresh=0)
    source.titles = [ALIEN, HEAT, DARK]

    report = service.sync({TitleKind.MOVIE: 10, TitleKind.SERIES: 10}, refresh=0)

    assert report.added[TitleKind.MOVIE].created == 1
    assert report.added[TitleKind.SERIES].created == 0
    assert {m.title for m in movies.movies.values()} == {"Heat", "Alien", "Dark"}


def test_sync_refreshes_the_titles_synced_longest_ago() -> None:
    service, source, movies, vectors = _sync()
    service.sync({TitleKind.MOVIE: 10, TitleKind.SERIES: 10}, refresh=0)
    heat = next(m for m in movies.movies.values() if m.title == "Heat")
    long_ago = datetime.now(UTC) - timedelta(days=150)
    movies.movies[heat.movie_id] = heat.model_copy(update={"tmdb_synced_at": long_ago})
    source.titles = [catalog_title(1, "Heat", 1995, overview="New"), DARK]

    report = service.sync({}, refresh=1)

    refreshed = movies.movies[heat.movie_id]
    assert report.refreshed.updated == 1
    assert refreshed.plot == "New"
    assert refreshed.tmdb_synced_at is not None
    assert refreshed.tmdb_synced_at > long_ago
    assert vectors.deleted == [heat.movie_id]
    assert report.revectorize == 1
