from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.dto.movie import MovieDTO, MovieShortDTO
from apps.movies.core.service.catalog_import_service import CatalogImportService
from apps.movies.core.service.catalog_lookup_service import (
    LOOKUP_TTL,
    CatalogLookupService,
)
from apps.movies.core.service.search_movie_by_name_service import (
    SearchMovieByNameService,
)
from apps.tests.fakes import (
    FakeCatalogSource,
    FakeTransactionManager,
    InMemoryMoviesRepository,
    InMemoryMovieVectorsRepository,
    catalog_title,
)

MAJOR = catalog_title(61227, "Major", 2014, kind=TitleKind.SERIES, title_ru="Мажор")
HEAT = catalog_title(949, "Heat", 1995)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 2, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


CLOCK = Clock()


def _lookup() -> tuple[
    CatalogLookupService, FakeCatalogSource, InMemoryMoviesRepository, list[int]
]:
    transactions = FakeTransactionManager()
    movies = InMemoryMoviesRepository(transactions)
    source = FakeCatalogSource([MAJOR, HEAT])
    added_calls: list[int] = []
    service = CatalogLookupService(
        catalog_source=source,
        movies_repo=movies,
        catalog_import_service=CatalogImportService(
            source, movies, InMemoryMovieVectorsRepository(transactions), transactions
        ),
        transactions=transactions,
        on_titles_added=lambda: added_calls.append(1),
        clock=CLOCK,
    )
    return service, source, movies, added_calls


def test_lookup_adds_found_titles_and_starts_vectorization() -> None:
    service, _, movies, added_calls = _lookup()

    added = service.lookup(["мажор"])

    assert added == 1
    (movie,) = movies.movies.values()
    assert (movie.title_ru, movie.kind, movie.tmdb_id) == (
        "Мажор",
        TitleKind.SERIES,
        61227,
    )
    assert added_calls == [1]


def test_lookup_known_titles_are_not_added_again() -> None:
    service, _, movies, added_calls = _lookup()
    service.lookup(["Major"])

    added = service.lookup(["Мажор"])

    assert added == 0
    assert len(movies.movies) == 1
    assert added_calls == [1]


def test_lookup_same_query_is_searched_once_a_day() -> None:
    CLOCK.now = datetime(2026, 12, 2, tzinfo=UTC)
    service, source, _, _ = _lookup()

    service.lookup(["Nothing", " nothing "])
    service.lookup(["NOTHING"])
    CLOCK.now += LOOKUP_TTL + timedelta(seconds=1)
    service.lookup(["nothing"])

    # Case and spaces do not make a new query; after a day it is sent again.
    assert source.searched == ["Nothing", "nothing"]
    assert len(source.searched) == 2


def test_lookup_catalog_down_adds_nothing_and_retries_later() -> None:
    service, source, movies, _ = _lookup()
    source.available = False

    assert service.lookup(["Heat"]) == 0

    source.available = True
    assert service.lookup(["Heat"]) == 1
    assert len(movies.movies) == 1


class StaticByName:
    def __init__(self, movies: list[MovieDTO]) -> None:
        self.movies = movies
        self.calls = 0

    def find_by_name(self, name: str, limit: int) -> list[MovieDTO]:
        self.calls += 1
        return [
            m
            for m in self.movies
            if name.casefold() in (m.title + " " + (m.title_ru or "")).casefold()
        ][:limit]

    def get_movies_by_ids(self, movie_ids: list[UUID]) -> list[MovieDTO]:
        raise NotImplementedError

    def get_movies_without_vectors(self) -> list[MovieShortDTO]:
        raise NotImplementedError


class RecordingLookup:
    def __init__(self, catalog: StaticByName, add: MovieDTO | None) -> None:
        self._catalog = catalog
        self._add = add
        self.queries: list[str] = []

    def lookup(self, queries: Sequence[str]) -> int:
        self.queries.extend(queries)
        if self._add is None:
            return 0
        self._catalog.movies.append(self._add)
        return 1


def _movie(title: str, title_ru: str | None = None) -> MovieDTO:
    return MovieDTO(
        movie_id=uuid4(),
        kind=TitleKind.SERIES,
        release_year=2014,
        title=title,
        title_ru=title_ru,
        origin=None,
        director=None,
        cast=None,
        genre=None,
        wiki_page=None,
        plot=None,
        overview_ru=None,
        tmdb_id=None,
        imdb_id=None,
        tmdb_rating=None,
        seasons_count=None,
    )


def test_search_by_name_exact_match_does_not_call_external_catalog() -> None:
    catalog = StaticByName([_movie("Major", "Мажор")])
    lookup = RecordingLookup(catalog, add=None)
    service = SearchMovieByNameService(catalog, lookup)

    found = service.find("мажор", 5)

    assert [m.title for m in found] == ["Major"]
    assert lookup.queries == []


def test_search_by_name_missing_title_is_looked_up_and_found() -> None:
    catalog = StaticByName([_movie("Force Majeure", "Форс-мажор")])
    lookup = RecordingLookup(catalog, add=_movie("Major", "Мажор"))
    service = SearchMovieByNameService(catalog, lookup)

    found = service.find("Мажор", 5)

    assert lookup.queries == ["Мажор"]
    assert [m.title for m in found] == ["Force Majeure", "Major"]
    assert catalog.calls == 2
