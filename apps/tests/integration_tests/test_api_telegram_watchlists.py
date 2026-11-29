from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

LOGIN = {"telegramId": 42, "telegramUsername": "harry_potter", "firstName": "Harry"}


def _invite(client: TestClient, username: str = "@Harry_Potter") -> str:
    response = client.post("/telegram-accounts", json={"telegramUsername": username})
    assert response.status_code == 201
    return response.json()["telegramAccountId"]


def _login(client: TestClient, **overrides: Any) -> dict[str, Any]:
    response = client.post("/telegram/login", json={**LOGIN, **overrides})
    assert response.status_code == 200, response.json()
    return response.json()


def _movie_ids(client: TestClient) -> dict[str, str]:
    client.post("/update-movies")
    return {
        title: client.get(f"/movies/by_name/{title}").json()[0]["movieId"]
        for title in ("Titanic", "Alien", "Casablanca")
    }


def test_telegram_invite_then_login_creates_user_without_personal_data(
    client: TestClient,
) -> None:
    _invite(client)

    login = _login(client)

    assert (login["userName"], login["name"]) == ("harry_potter", "Harry")
    user = client.get(f"/users/{login['userId']}").json()
    assert (user["surname"], user["email"]) == (None, None)
    (account,) = client.get("/telegram-accounts").json()
    assert (account["telegramId"], account["userId"]) == (42, login["userId"])
    assert account["linkedAt"] is not None


def test_telegram_login_without_invite_returns_403(client: TestClient) -> None:
    response = client.post("/telegram/login", json=LOGIN)

    assert response.status_code == 403


def test_telegram_invite_duplicate_returns_400_and_invalid_returns_422(
    client: TestClient,
) -> None:
    _invite(client)

    assert (
        client.post(
            "/telegram-accounts", json={"telegramUsername": "HARRY_POTTER"}
        ).status_code
        == 400
    )
    assert (
        client.post("/telegram-accounts", json={"telegramUsername": "a b"}).status_code
        == 422
    )


def test_telegram_revoke_deletes_user_with_watchlist_and_reviews(
    client: TestClient,
) -> None:
    movies = _movie_ids(client)
    account_id = _invite(client)
    user_id = _login(client)["userId"]
    client.put(f"/users/{user_id}/ratings/{movies['Titanic']}", json={"score": 9})

    assert client.delete(f"/telegram-accounts/{account_id}").status_code == 204

    assert client.get(f"/users/{user_id}").status_code == 404
    assert client.get("/telegram-accounts").json() == []
    assert (
        client.get(f"/review?userId={user_id}&movieId={movies['Titanic']}").status_code
        == 404
    )
    assert client.delete(f"/telegram-accounts/{account_id}").status_code == 404


def test_watchlist_put_get_list_delete(client: TestClient) -> None:
    movies = _movie_ids(client)
    _invite(client)
    user = f"/users/{_login(client)['userId']}"

    added = client.put(
        f"{user}/watchlist/{movies['Titanic']}", json={"status": "planned"}
    )
    client.put(f"{user}/watchlist/{movies['Alien']}", json={"status": "watched"})
    client.put(f"{user}/watchlist/{movies['Casablanca']}", json={"status": "watching"})
    changed = client.put(
        f"{user}/watchlist/{movies['Titanic']}", json={"status": "watching"}
    )

    assert added.status_code == 200 and added.json()["status"] == "planned"
    assert changed.json()["status"] == "watching"
    assert changed.json()["addedAt"] == added.json()["addedAt"]
    page = client.get(f"{user}/watchlist").json()
    # watching (recently changed first), then watched
    assert [item["title"] for item in page["items"]] == [
        "Titanic",
        "Casablanca",
        "Alien",
    ]
    assert page["total"] == 3
    watched = client.get(f"{user}/watchlist", params={"status": "watched"}).json()
    assert [item["title"] for item in watched["items"]] == ["Alien"]
    second_page = client.get(
        f"{user}/watchlist", params={"limit": 2, "offset": 2}
    ).json()
    assert ([i["title"] for i in second_page["items"]], second_page["total"]) == (
        ["Alien"],
        3,
    )

    assert client.delete(f"{user}/watchlist/{movies['Alien']}").status_code == 204
    assert client.get(f"{user}/watchlist/{movies['Alien']}").status_code == 404
    assert client.delete(f"{user}/watchlist/{movies['Alien']}").status_code == 404


def test_watchlist_unknown_movie_returns_404_and_bad_status_422(
    client: TestClient,
) -> None:
    _invite(client)
    user = f"/users/{_login(client)['userId']}"

    assert (
        client.put(
            f"{user}/watchlist/{uuid4()}", json={"status": "planned"}
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"{user}/watchlist/{uuid4()}", json={"status": "dropped"}
        ).status_code
        == 422
    )


def test_rate_marks_watched_and_shows_my_score(client: TestClient) -> None:
    movies = _movie_ids(client)
    _invite(client)
    user_id = _login(client)["userId"]
    url = f"/users/{user_id}/ratings/{movies['Titanic']}"

    first = client.put(url, json={"score": 7})
    second = client.put(url, json={"score": 9})

    assert first.status_code == 200
    assert (second.json()["status"], second.json()["myScore"]) == ("watched", 9)
    review = client.get(f"/review?userId={user_id}&movieId={movies['Titanic']}").json()
    assert (review["score"], review["text"]) == (9, None)
    assert client.put(url, json={"score": 11}).status_code == 422


def test_get_movie_by_id(client: TestClient) -> None:
    movie_id = _movie_ids(client)["Alien"]

    assert client.get(f"/movies/{movie_id}").json()["title"] == "Alien"
    assert client.get(f"/movies/{uuid4()}").status_code == 404
    # fixed paths are not shadowed by /movies/{movie_id}
    assert client.get("/movies/search", params={"q": "space"}).status_code == 200
