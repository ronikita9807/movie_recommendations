from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

USER = {"name": "Harry", "surname": "Potter", "userName": "harry", "email": "h@x.io"}


@pytest.fixture
def ids(client: TestClient) -> Iterator[dict[str, str]]:
    client.post("/update-movies")
    user_id = client.post("/user", json=USER).json()["userId"]
    movie_id = client.get("/movies/by_name/Titanic").json()[0]["movieId"]
    yield {"userId": user_id, "movieId": movie_id}


def _review(ids: dict[str, str], **overrides: Any) -> dict[str, Any]:
    return {**ids, "text": "Great", "score": 9, **overrides}


def test_create_user_duplicate_user_name_returns_400(client: TestClient) -> None:
    assert client.post("/user", json=USER).status_code == 200

    response = client.post("/user", json={**USER, "email": "other@x.io"})

    assert response.status_code == 400


def test_failed_request_does_not_break_following_requests(client: TestClient) -> None:
    # Regression: a shared session left a transaction open after an error and
    # every following request returned 500.
    client.post("/user", json=USER)
    assert client.post("/user", json=USER).status_code == 400

    assert client.get("/movies/by_name/anything").status_code == 200
    assert client.post("/user", json={**USER, "userName": "ron"}).status_code == 200


def test_parallel_requests_succeed(client: TestClient) -> None:
    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(
            pool.map(lambda _: client.get("/movies/by_name/a").status_code, range(30))
        )

    assert set(codes) == {200}


def test_create_review_duplicate_returns_400(
    client: TestClient, ids: dict[str, str]
) -> None:
    assert client.post("/review", json=_review(ids)).status_code == 200

    assert client.post("/review", json=_review(ids)).status_code == 400


def test_create_review_unknown_movie_returns_404(
    client: TestClient, ids: dict[str, str]
) -> None:
    response = client.post("/review", json=_review(ids, movieId=str(uuid4())))

    assert response.status_code == 404


@pytest.mark.parametrize("score", [0, 11])
def test_create_review_score_out_of_range_returns_422(
    client: TestClient, ids: dict[str, str], score: int
) -> None:
    assert client.post("/review", json=_review(ids, score=score)).status_code == 422


def test_update_review_changes_text_and_score(
    client: TestClient, ids: dict[str, str]
) -> None:
    client.post("/review", json=_review(ids))

    response = client.patch("/review", json=_review(ids, text="Edited", score=7))

    assert response.status_code == 200
    reviews = client.get("/reviews/by_user_name/harry").json()["reviews"]
    assert reviews == [
        {"userName": "harry", "movieName": "Titanic", "text": "Edited", "score": 7}
    ]


def test_update_review_missing_returns_404(
    client: TestClient, ids: dict[str, str]
) -> None:
    assert client.patch("/review", json=_review(ids)).status_code == 404


def test_delete_review_then_again_returns_204_then_404(
    client: TestClient, ids: dict[str, str]
) -> None:
    client.post("/review", json=_review(ids))

    first = client.request("DELETE", "/review", json=ids)
    second = client.request("DELETE", "/review", json=ids)

    assert (first.status_code, second.status_code) == (204, 404)


def test_get_user_by_id_and_by_name(client: TestClient) -> None:
    user_id = client.post("/user", json=USER).json()["userId"]
    client.post("/user", json={**USER, "userName": "hermione"})

    by_id = client.get(f"/users/{user_id}")
    by_name = client.get("/users", params={"name": "HAR"})

    assert by_id.status_code == 200
    assert by_id.json() == {**USER, "userId": user_id}
    assert [u["userName"] for u in by_name.json()] == ["harry"]


def test_get_user_missing_returns_404(client: TestClient) -> None:
    assert client.get(f"/users/{uuid4()}").status_code == 404


def test_get_review_existing_and_missing(
    client: TestClient, ids: dict[str, str]
) -> None:
    client.post("/review", json=_review(ids))

    found = client.get("/review", params=ids)
    missing = client.get("/review", params={**ids, "movieId": str(uuid4())})

    assert found.status_code == 200
    assert found.json()["movieName"] == "Titanic"
    assert missing.status_code == 404


def test_find_users_treats_like_wildcards_literally(client: TestClient) -> None:
    client.post("/user", json={**USER, "userName": "john_doe", "email": "a@x.io"})
    client.post("/user", json={**USER, "userName": "johnXdoe", "email": "b@x.io"})

    response = client.get("/users", params={"name": "n_d"})

    assert [user["userName"] for user in response.json()] == ["john_doe"]
