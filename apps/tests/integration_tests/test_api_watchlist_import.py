from collections.abc import Iterator
from typing import Any

import pytest
from dependency_injector import providers
from fastapi.testclient import TestClient

from apps.dependencies import Container
from apps.tests.fakes import FakeTitleExtractor
from apps.watchlists.core.ports.dto.text_import import ExtractedTitle, TitleExtraction

pytestmark = pytest.mark.integration


def _user(client: TestClient) -> str:
    client.post("/telegram-accounts", json={"telegramUsername": "harry_potter"})
    login = {"telegramId": 42, "telegramUsername": "harry_potter", "firstName": "H"}
    return client.post("/telegram/login", json=login).json()["userId"]


def _import(
    client: TestClient, user_id: str, text: str, status: str = "planned"
) -> dict[str, Any]:
    response = client.post(
        f"/users/{user_id}/watchlist/import", json={"text": text, "status": status}
    )
    assert response.status_code == 200, response.json()
    return response.json()


def _titles(movies: list[dict[str, Any]]) -> list[str]:
    return [movie["title"] for movie in movies]


@pytest.fixture
def llm(app_container: Container) -> Iterator[FakeTitleExtractor]:
    extractor = FakeTitleExtractor(
        TitleExtraction(
            titles=[ExtractedTitle("Касабланка", original_title="Casablanca")],
            input_tokens=100,
            output_tokens=20,
        )
    )
    with app_container.llm_title_extractor.override(providers.Object(extractor)):
        app_container.watchlist_import_service.reset()
        yield extractor
    app_container.watchlist_import_service.reset()


def test_import_without_claude_key_adds_exact_matches_with_status(
    client: TestClient,
) -> None:
    client.post("/update-movies")
    user_id = _user(client)

    result = _import(
        client, user_id, "1. titanic — 9/10\n2. Navigatr\n3. Zzzzzz", "watched"
    )

    assert result["extractor"] == "lines"
    assert _titles(result["added"]) == ["Titanic"]
    # Only similar ("The Navigator") is not guessed without the LLM
    assert result["notFound"] == ["Navigatr", "Zzzzzz"]
    (item,) = client.get(f"/users/{user_id}/watchlist").json()["items"]
    assert (item["title"], item["status"]) == ("Titanic", "watched")


def test_import_again_keeps_titles_already_in_list(client: TestClient) -> None:
    client.post("/update-movies")
    user_id = _user(client)
    _import(client, user_id, "Titanic", "watched")

    result = _import(client, user_id, "Titanic\nAlien", "planned")

    assert _titles(result["added"]) == ["Alien"]
    assert _titles(result["alreadyInList"]) == ["Titanic"]
    statuses = {
        i["title"]: i["status"]
        for i in client.get(f"/users/{user_id}/watchlist").json()["items"]
    }
    assert statuses == {"Titanic": "watched", "Alien": "planned"}


def test_import_with_claude_uses_original_title_and_counts_the_limit(
    client: TestClient, llm: FakeTitleExtractor
) -> None:
    client.post("/update-movies")
    user_id = _user(client)

    results = [_import(client, user_id, "Касабланка") for _ in range(6)]

    assert [r["extractor"] for r in results] == ["claude"] * 5 + ["lines"]
    assert results[-1]["llmLimitReached"]
    assert llm.calls == 5
    assert _titles(results[0]["added"]) == ["Casablanca"]


def test_import_unknown_user_returns_404(client: TestClient) -> None:
    response = client.post(
        "/users/3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f/watchlist/import",
        json={"text": "Titanic", "status": "planned"},
    )

    assert response.status_code == 404


def test_import_blank_text_or_no_status_returns_422(client: TestClient) -> None:
    url = "/users/3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f/watchlist/import"

    assert (
        client.post(url, json={"text": " \n ", "status": "planned"}).status_code == 422
    )
    assert client.post(url, json={"text": "Titanic"}).status_code == 422


def test_bulk_add_unknown_movie_adds_nothing_and_returns_404(
    client: TestClient,
) -> None:
    client.post("/update-movies")
    user_id = _user(client)
    titanic = client.get("/movies/by_name/Titanic").json()[0]["movieId"]

    response = client.post(
        f"/users/{user_id}/watchlist/bulk",
        json={
            "movieIds": [titanic, "3f2b8c1e-5d4a-4e8b-9c7d-1a2b3c4d5e6f"],
            "status": "planned",
        },
    )

    assert response.status_code == 404
    assert client.get(f"/users/{user_id}/watchlist").json()["total"] == 0
