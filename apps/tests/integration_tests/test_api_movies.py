import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor

import pytest
from dependency_injector import providers
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from apps.dependencies import Container
from apps.movies.infra.persistence.database.movie_vector.movie_vector import (
    VECTOR_DIMENSIONS,
)
from apps.tests.fakes import KeywordVectorizer
from apps.tests.integration_tests.conftest import KEYWORDS, vectorize

pytestmark = pytest.mark.integration


def _count(database_url: str, table: str) -> int:
    engine = create_engine(database_url)
    with engine.connect() as connection:
        count = connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
    engine.dispose()
    return count


def _search(client: TestClient, description: str, **params: int) -> list[str]:
    response = client.get("/movies/search", params={"q": description, **params})
    assert response.status_code == 200
    return [movie["title"] for movie in response.json()]


def test_update_movies_twice_second_call_returns_409(
    client: TestClient, database_url: str
) -> None:
    assert client.post("/update-movies").status_code == 200

    response = client.post("/update-movies")

    assert response.status_code == 409
    assert _count(database_url, "movie") == 4


def test_update_movies_waits_for_concurrent_load_and_returns_409(
    client: TestClient, database_url: str
) -> None:
    # Another loader in the middle of its transaction: it holds the catalog
    # lock and has inserted a movie that is not committed yet.
    engine = create_engine(database_url)
    with engine.connect() as other, ThreadPoolExecutor(1) as pool:
        other.execute(text("LOCK TABLE movie IN SHARE ROW EXCLUSIVE MODE"))
        other.execute(
            text(
                "INSERT INTO movie (movie_id, release_year, title, origin, director,"
                ' "cast", genre, wiki_page, plot) VALUES (gen_random_uuid(), 1999,'
                " 'Other', 'x', 'x', 'x', 'x', 'x', 'x')"
            )
        )
        request = pool.submit(client.post, "/update-movies")
        time.sleep(1)
        assert not request.done(), "the load must wait for the other transaction"
        other.commit()

        response = request.result(timeout=30)
    engine.dispose()

    # Without the lock it would not see the uncommitted movie and load the
    # catalog a second time.
    assert response.status_code == 409
    assert _count(database_url, "movie") == 1


def test_find_by_name_returns_camel_case_movie_with_id(client: TestClient) -> None:
    client.post("/update-movies")

    response = client.get("/movies/by_name/titan")

    assert response.status_code == 200
    [movie] = response.json()
    assert movie["title"] == "Titanic"
    assert {"movieId", "releaseYear", "wikiPage"} <= movie.keys()


def _titles_by_name(client: TestClient, name: str, **params: int) -> list[str]:
    response = client.get(f"/movies/by_name/{name}", params=params)
    assert response.status_code == 200
    return [movie["title"] for movie in response.json()]


def test_find_by_name_orders_exact_then_prefix_then_alphabetical(
    client: TestClient,
) -> None:
    client.post("/update-movies")

    # Titles with "a": Alien starts with it, the rest are alphabetical.
    assert _titles_by_name(client, "A") == [
        "Alien",
        "Casablanca",
        "The Navigator",
        "Titanic",
    ]
    assert _titles_by_name(client, "a", limit=2) == ["Alien", "Casablanca"]


def test_find_by_name_treats_like_wildcards_literally(client: TestClient) -> None:
    client.post("/update-movies")

    # Unescaped, "_" matches any character and "%" anything: every movie.
    assert _titles_by_name(client, "_") == []
    assert _titles_by_name(client, "%25") == []  # URL-encoded "%"


def test_find_by_name_rejects_limit_out_of_range(client: TestClient) -> None:
    assert client.get("/movies/by_name/a", params={"limit": 0}).status_code == 422
    assert client.get("/movies/by_name/a", params={"limit": 201}).status_code == 422


def test_search_by_description_orders_by_relevance(client: TestClient) -> None:
    client.post("/update-movies")
    vectorize(client)

    titles = _search(client, "ship")

    # cosine: The Navigator ("ship") = 1.0, Titanic ("ship love ship") ~ 0.89
    assert titles[:2] == ["The Navigator", "Titanic"]
    assert _search(client, "space")[0] == "Alien"


def test_search_limit_and_text_with_slash_and_question_mark(
    client: TestClient,
) -> None:
    client.post("/update-movies")
    vectorize(client)

    assert _search(client, "ship", limit=1) == ["The Navigator"]
    # Would break a path parameter: "/" splits the path, "?" starts the query.
    assert _search(client, "space ship? love/hate")[0]


def test_search_validates_query(client: TestClient) -> None:
    assert client.get("/movies/search").status_code == 422
    assert client.get("/movies/search", params={"q": ""}).status_code == 422
    assert client.get("/movies/search", params={"q": "x" * 1001}).status_code == 422
    assert (
        client.get("/movies/search", params={"q": "x", "limit": 51}).status_code == 422
    )


def test_deprecated_description_paths_still_work(client: TestClient) -> None:
    client.post("/update-movies")
    vectorize(client)

    for path in ("/movies/by_description/ship", "/movies/by_desription/ship"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json()[0]["title"] == "The Navigator"


def test_update_vectors_rerun_only_fills_missing(
    client: TestClient, database_url: str
) -> None:
    client.post("/update-movies")
    vectorize(client)
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "DELETE FROM movie_vector WHERE movie_id IN "
                "(SELECT movie_id FROM movie WHERE title = 'Alien')"
            )
        )
    engine.dispose()

    status = vectorize(client)

    assert status["vectorizedMovies"] == status["totalMovies"] == 4
    assert _count(database_url, "movie_vector") == 4


def test_old_misspelled_search_path_still_works(client: TestClient) -> None:
    client.post("/update-movies")
    vectorize(client)

    response = client.get("/movies/by_desription/space")

    assert response.status_code == 200
    assert response.json()[0]["title"] == "Alien"


def test_delete_movies_cascades_to_vectors_and_reviews(
    client: TestClient, database_url: str
) -> None:
    client.post("/update-movies")
    vectorize(client)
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


class GatedVectorizer(KeywordVectorizer):
    """Blocks document embedding until the test opens the gate."""

    def __init__(self) -> None:
        super().__init__(KEYWORDS, dimensions=VECTOR_DIMENSIONS)
        self.gate = threading.Event()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        assert self.gate.wait(10), "test did not open the gate"
        return super().embed_documents(texts)


@pytest.fixture
def gated_vectorizer(app_container: Container) -> Iterator[GatedVectorizer]:
    vectorizer = GatedVectorizer()
    app_container.vector_representation_service.override(providers.Object(vectorizer))
    app_container.movie_vectors_generation_service.reset()
    app_container.vectorization_job.reset()
    yield vectorizer
    vectorizer.gate.set()
    app_container.vectorization_job().stop(timeout=10)
    app_container.vector_representation_service.reset_last_overriding()
    app_container.movie_vectors_generation_service.reset()
    app_container.vectorization_job.reset()


def test_vectorization_runs_in_background_and_blocks_deletes(
    client: TestClient, gated_vectorizer: GatedVectorizer
) -> None:
    client.post("/update-movies")

    response = client.post("/update-movies-vectors")

    # Answered right away while the work is still blocked.
    assert response.status_code == 202
    assert response.json()["state"] == "running"
    assert response.json()["totalMovies"] == 4
    assert client.post("/update-movies-vectors").json()["state"] == "running"
    assert client.delete("/movies-vectors").status_code == 409
    assert client.delete("/movies").status_code == 409

    gated_vectorizer.gate.set()
    deadline = time.monotonic() + 10
    while (status := client.get("/movies-vectors/status").json())["state"] == "running":
        assert time.monotonic() < deadline
        time.sleep(0.05)

    assert status["state"] == "succeeded"
    assert status["vectorizedMovies"] == 4
    assert client.delete("/movies-vectors").status_code == 200
