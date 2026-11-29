from collections.abc import Iterator

import pytest
from dependency_injector import providers
from fastapi.testclient import TestClient

from apps import cli
from apps.dependencies import Container
from apps.movies.core.domain.movie import TitleKind
from apps.tests.fakes import FakeCatalogSource, catalog_title
from apps.tests.integration_tests.conftest import vectorize

pytestmark = pytest.mark.integration

TITLES = [
    # Same title and year as the CSV movie "Titanic" (conftest): linked to it
    catalog_title(597, "Titanic", 2000, title_ru="Титаник", rating=7.9),
    catalog_title(949, "Heat", 1995, title_ru="Схватка", votes=9000),
    # No English overview: nothing to build a search vector from
    catalog_title(950, "Silent", 1999, overview=None),
    catalog_title(
        1396, "Breaking Bad", 2008, kind=TitleKind.SERIES, title_ru="Во все тяжкие"
    ),
]


@pytest.fixture
def tmdb(app_container: Container) -> Iterator[FakeCatalogSource]:
    source = FakeCatalogSource(list(TITLES))
    with app_container.catalog_source.override(providers.Object(source)):
        app_container.catalog_import_service.reset()
        yield source
    app_container.catalog_import_service.reset()


def test_cli_import_tmdb_links_csv_movies_and_adds_new_titles(
    client: TestClient,
    app_container: Container,
    tmdb: FakeCatalogSource,
    capsys: pytest.CaptureFixture[str],
) -> None:
    client.post("/update-movies")

    code = cli.main(
        ["import-tmdb", "--movies", "10", "--series", "10"], container=app_container
    )

    assert code == 0
    out = capsys.readouterr().out
    assert "Done movie: 2 new, 1 linked to CSV movies, 0 refreshed" in out
    assert "Done series: 1 new" in out
    (titanic,) = client.get("/movies/by_name/Titanic").json()
    assert (titanic["titleRu"], titanic["tmdbId"], titanic["kind"]) == (
        "Титаник",
        597,
        "movie",
    )
    # The linked CSV movie keeps its Wikipedia plot (better description search)
    assert titanic["plot"] == "ship love ship"


def test_search_by_russian_title_finds_movies_and_series(
    client: TestClient, app_container: Container, tmdb: FakeCatalogSource
) -> None:
    cli.main(["import-tmdb"], container=app_container)

    series = client.get("/movies/by_name/во все").json()
    movie = client.get("/movies/by_name/Схватка").json()

    assert [(s["title"], s["kind"], s["seasonsCount"]) for s in series] == [
        ("Breaking Bad", "series", 3)
    ]
    assert [m["titleRu"] for m in movie] == ["Схватка"]


def test_titles_without_text_are_not_vectorized(
    client: TestClient, app_container: Container, tmdb: FakeCatalogSource
) -> None:
    cli.main(["import-tmdb"], container=app_container)

    status = vectorize(client)

    # Heat, Titanic (TMDB-only, has an overview), Breaking Bad; not "Silent"
    assert status["totalMovies"] == status["vectorizedMovies"] == 3


def test_import_tmdb_again_refreshes_without_duplicates(
    client: TestClient,
    app_container: Container,
    tmdb: FakeCatalogSource,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["import-tmdb"], container=app_container)
    tmdb.titles = [catalog_title(949, "Heat", 1995, title_ru="Схватка", rating=8.3)]

    cli.main(["import-tmdb", "--series", "0"], container=app_container)

    assert "Done movie: 0 new, 0 linked to CSV movies, 1 refreshed" in (
        capsys.readouterr().out
    )
    (heat,) = client.get("/movies/by_name/Heat").json()
    assert heat["tmdbRating"] == 8.3
