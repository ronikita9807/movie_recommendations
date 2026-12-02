from collections.abc import Iterator

import pytest
from dependency_injector import providers
from fastapi.testclient import TestClient

from apps.dependencies import Container
from apps.movies.core.domain.movie import TitleKind
from apps.tests.fakes import FakeCatalogSource, catalog_title
from apps.tests.integration_tests.conftest import vectorize

pytestmark = pytest.mark.integration

MAJOR = catalog_title(
    61227,
    "Major",
    2014,
    kind=TitleKind.SERIES,
    title_ru="Мажор",
    overview="A rich kid joins the police",
)


@pytest.fixture
def tmdb(app_container: Container) -> Iterator[FakeCatalogSource]:
    source = FakeCatalogSource([MAJOR])
    dependent = (
        app_container.catalog_import_service,
        app_container.catalog_lookup_service,
        app_container.search_movie_by_name_service,
        app_container.watchlist_import_service,
    )
    with (
        app_container.catalog_source.override(providers.Object(source)),
        app_container.catalog_lookup_enabled.override(providers.Object(True)),
    ):
        for provider in dependent:
            provider.reset()
        yield source
    for provider in dependent:
        provider.reset()


def test_search_by_name_adds_missing_title_from_tmdb(
    client: TestClient, tmdb: FakeCatalogSource
) -> None:
    found = client.get("/movies/by_name/мажор").json()

    assert [(m["title"], m["titleRu"], m["kind"]) for m in found] == [
        ("Major", "Мажор", "series")
    ]
    # Now in our catalog: found without asking TMDB again.
    assert client.get("/movies/by_name/Major").json()[0]["tmdbId"] == 61227
    assert tmdb.searched == ["мажор"]
    status = vectorize(client)
    assert status["vectorizedMovies"] == 1


def test_search_by_name_without_tmdb_token_uses_our_catalog_only(
    client: TestClient,
) -> None:
    assert client.get("/movies/by_name/Мажор").json() == []


def test_import_finds_title_missing_from_catalog_via_tmdb(
    client: TestClient, tmdb: FakeCatalogSource
) -> None:
    client.post("/telegram-accounts", json={"telegramUsername": "harry_potter"})
    login = {"telegramId": 42, "telegramUsername": "harry_potter", "firstName": "H"}
    user_id = client.post("/telegram/login", json=login).json()["userId"]

    preview = client.post(
        f"/users/{user_id}/watchlist/import", json={"text": "1. Мажор"}
    ).json()

    (item,) = preview["items"]
    assert (item["status"], item["candidates"][0]["title"]) == ("matched", "Major")
