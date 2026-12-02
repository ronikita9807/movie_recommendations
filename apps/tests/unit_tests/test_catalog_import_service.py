from apps.movies.core.domain.movie import Movie, TitleKind
from apps.movies.core.service.catalog_import_service import CatalogImportService
from apps.tests.fakes import (
    FakeCatalogSource,
    FakeTransactionManager,
    InMemoryMoviesRepository,
    InMemoryMovieVectorsRepository,
    catalog_title,
)


def _csv_movie(title: str, year: int, plot: str = "Long Wikipedia plot") -> Movie:
    return Movie(
        release_year=year,
        title=title,
        origin="American",
        director="CSV Director",
        cast="CSV Cast",
        genre="drama",
        wiki_page=f"https://en.wikipedia.org/wiki/{title}",
        plot=plot,
    )


def _service(
    source: FakeCatalogSource, movies: list[Movie] | None = None
) -> tuple[CatalogImportService, InMemoryMoviesRepository]:
    transactions = FakeTransactionManager()
    repo = InMemoryMoviesRepository(transactions)
    repo.movies = {movie.movie_id: movie for movie in movies or []}
    service = CatalogImportService(
        catalog_source=source,
        movies_repo=repo,
        movie_vectors_repo=InMemoryMovieVectorsRepository(transactions),
        transactions=transactions,
    )
    return service, repo


def test_import_new_titles_creates_them_with_tmdb_fields() -> None:
    source = FakeCatalogSource(
        [catalog_title(1, "Heat", 1995, title_ru="Схватка", directors=["Michael Mann"])]
    )
    service, repo = _service(source)

    stats = service.import_popular(TitleKind.MOVIE, limit=10)

    (movie,) = repo.movies.values()
    assert (stats.created, stats.updated, stats.linked) == (1, 0, 0)
    assert (movie.tmdb_id, movie.title, movie.title_ru) == (1, "Heat", "Схватка")
    assert (movie.director, movie.plot) == ("Michael Mann", "Heat overview")
    assert movie.wiki_page is None and movie.tmdb_synced_at is not None


def test_import_twice_refreshes_instead_of_duplicating() -> None:
    source = FakeCatalogSource([catalog_title(1, "Heat", 1995, rating=7.0)])
    service, repo = _service(source)
    service.import_popular(TitleKind.MOVIE, limit=10)
    source.titles = [catalog_title(1, "Heat", 1995, rating=8.3)]

    stats = service.import_popular(TitleKind.MOVIE, limit=10)

    (movie,) = repo.movies.values()
    assert (stats.created, stats.updated) == (0, 1)
    assert movie.tmdb_rating == 8.3


def test_import_links_unique_csv_movie_and_keeps_its_plot() -> None:
    csv_movie = _csv_movie("Titanic", 1997)
    source = FakeCatalogSource(
        [catalog_title(597, "titanic ", 1997, title_ru="Титаник", directors=["JC"])]
    )
    service, repo = _service(source, [csv_movie])

    stats = service.import_popular(TitleKind.MOVIE, limit=10)

    (movie,) = repo.movies.values()
    assert (stats.linked, stats.created) == (1, 0)
    assert movie.movie_id == csv_movie.movie_id
    assert (movie.tmdb_id, movie.title_ru) == (597, "Титаник")
    assert (movie.title, movie.plot, movie.director) == (
        "Titanic",
        "Long Wikipedia plot",
        "CSV Director",
    )


def test_import_matches_csv_by_original_title() -> None:
    csv_movie = _csv_movie("Amélie", 2001)
    source = FakeCatalogSource(
        [catalog_title(194, "Amelie", 2001, original_title="Amélie")]
    )
    service, repo = _service(source, [csv_movie])

    assert service.import_popular(TitleKind.MOVIE, limit=10).linked == 1


def test_import_ambiguous_csv_match_creates_new_title() -> None:
    remakes = [_csv_movie("Hamlet", 1990), _csv_movie("Hamlet", 1990)]
    source = FakeCatalogSource([catalog_title(10, "Hamlet", 1990)])
    service, repo = _service(source, remakes)

    stats = service.import_popular(TitleKind.MOVIE, limit=10)

    assert (stats.linked, stats.created) == (0, 1)
    assert all(movie.tmdb_id is None for movie in remakes)


def test_import_series_is_never_linked_to_csv_movies() -> None:
    csv_movie = _csv_movie("Fargo", 1996)
    source = FakeCatalogSource(
        [catalog_title(60622, "Fargo", 1996, kind=TitleKind.SERIES)]
    )
    service, repo = _service(source, [csv_movie])

    stats = service.import_popular(TitleKind.SERIES, limit=10)

    assert (stats.linked, stats.created) == (0, 1)
    series = next(m for m in repo.movies.values() if m.kind is TitleKind.SERIES)
    assert series.seasons_count == 3


def test_import_respects_limit_and_kind() -> None:
    source = FakeCatalogSource(
        [
            catalog_title(1, "A"),
            catalog_title(2, "B"),
            catalog_title(3, "Show", kind=TitleKind.SERIES),
        ]
    )
    service, repo = _service(source)

    service.import_popular(TitleKind.MOVIE, limit=1)

    assert [m.tmdb_id for m in repo.movies.values()] == [1]


def test_import_links_csv_movie_despite_dashes_quotes_and_spaces() -> None:
    csv_movie = _csv_movie("The Hunger Games: Mockingjay – Part 1", 2014)
    source = FakeCatalogSource(
        [catalog_title(131631, "The Hunger Games: Mockingjay - Part 1", 2014)]
    )
    service, _ = _service(source, [csv_movie])

    assert service.import_popular(TitleKind.MOVIE, limit=10).linked == 1


def test_import_same_title_other_year_is_not_linked() -> None:
    source = FakeCatalogSource([catalog_title(1, "Titanic", 1953)])
    service, _ = _service(source, [_csv_movie("Titanic", 1997)])

    assert service.import_popular(TitleKind.MOVIE, limit=10).created == 1


def test_refresh_with_changed_overview_drops_the_vector() -> None:
    source = FakeCatalogSource([catalog_title(1, "Heat", 1995, overview="Old")])
    transactions = FakeTransactionManager()
    repo = InMemoryMoviesRepository(transactions)
    vectors = InMemoryMovieVectorsRepository(transactions)
    service = CatalogImportService(source, repo, vectors, transactions)
    service.import_titles(TitleKind.MOVIE, [1])
    service.import_titles(TitleKind.MOVIE, [1])  # same text: vector kept
    source.titles = [catalog_title(1, "Heat", 1995, overview="New overview")]

    stats = service.import_titles(TitleKind.MOVIE, [1])

    (movie,) = repo.movies.values()
    assert stats.revectorize == 1
    assert vectors.deleted == [movie.movie_id]
