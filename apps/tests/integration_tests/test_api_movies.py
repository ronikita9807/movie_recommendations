import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

pytestmark = pytest.mark.integration


def _count(database_url: str, table: str) -> int:
    engine = create_engine(database_url)
    with engine.connect() as connection:
        count = connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
    engine.dispose()
    return count


def _search(client: TestClient, description: str) -> list[str]:
    response = client.get(f"/movies/by_description/{description}")
    assert response.status_code == 200
    return [movie["title"] for movie in response.json()]


def test_update_movies_twice_second_call_returns_409(
    client: TestClient, database_url: str
) -> None:
    assert client.post("/update-movies").status_code == 200

    response = client.post("/update-movies")

    assert response.status_code == 409
    assert _count(database_url, "movie") == 4


def test_find_by_name_returns_camel_case_movie_with_id(client: TestClient) -> None:
    client.post("/update-movies")

    response = client.get("/movies/by_name/titan")

    assert response.status_code == 200
    [movie] = response.json()
    assert movie["title"] == "Titanic"
    assert {"movieId", "releaseYear", "wikiPage"} <= movie.keys()


def test_search_by_description_orders_by_relevance(client: TestClient) -> None:
    client.post("/update-movies")
    client.post("/update-movies-vectors")

    titles = _search(client, "ship")

    # cosine: The Navigator ("ship") = 1.0, Titanic ("ship love ship") ~ 0.89
    assert titles[:2] == ["The Navigator", "Titanic"]
    assert _search(client, "space")[0] == "Alien"


def test_update_vectors_rerun_only_fills_missing(
    client: TestClient, database_url: str
) -> None:
    client.post("/update-movies")
    client.post("/update-movies-vectors")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "DELETE FROM movie_vector WHERE movie_id IN "
                "(SELECT movie_id FROM movie WHERE title = 'Alien')"
            )
        )
    engine.dispose()

    response = client.post("/update-movies-vectors")

    assert response.status_code == 200
    assert _count(database_url, "movie_vector") == 4


def test_old_misspelled_search_path_still_works(client: TestClient) -> None:
    client.post("/update-movies")
    client.post("/update-movies-vectors")

    response = client.get("/movies/by_desription/space")

    assert response.status_code == 200
    assert response.json()[0]["title"] == "Alien"


def test_delete_movies_cascades_to_vectors_and_reviews(
    client: TestClient, database_url: str
) -> None:
    client.post("/update-movies")
    client.post("/update-movies-vectors")
    user_id = client.post(
        "/user",
        json={"name": "H", "surname": "P", "userName": "harry", "email": "h@x.io"},
    ).json()["userId"]
    movie_id = client.get("/movies/by_name/Alien").json()[0]["movieId"]
    client.post(
        "/review",
        json={"userId": user_id, "movieId": movie_id, "text": "Ok", "score": 5},
    )

    assert client.delete("/movies").status_code == 200

    assert _count(database_url, "movie_vector") == 0
    assert _count(database_url, "reviews") == 0
