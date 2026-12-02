import os
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dependency_injector import providers
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.docker_client import DockerClient

from apps.dependencies import Container
from apps.movies.infra.persistence.database.movie_vector.movie_vector import (
    VECTOR_DIMENSIONS,
)
from apps.routers.api.security import API_KEY_HEADER
from apps.shared.settings import Settings
from apps.tests.fakes import FakeMoviesSource, KeywordVectorizer

ROOT = Path(__file__).resolve().parents[3]
PGVECTOR_IMAGE = "pgvector/pgvector:pg17"  # same as docker-compose.yml
API_KEY = "test-api-key-0123456789"

KEYWORDS = ["ship", "space", "love"]
MOVIES: list[dict[str, str | int]] = [
    {"title": "Titanic", "plot": "ship love ship"},
    {"title": "Alien", "plot": "space"},
    {"title": "The Navigator", "plot": "ship"},
    {"title": "Casablanca", "plot": "love"},
]
MOVIES = [
    {
        "release_year": 2000 + i,
        "origin": "American",
        "director": "Someone",
        "cast": "Someone Else",
        "genre": "drama",
        "wiki_page": f"https://en.wikipedia.org/wiki/{movie['title']}",
        **movie,
    }
    for i, movie in enumerate(MOVIES)
]


def alembic_config(database_url: str) -> Config:
    os.environ["DATABASE_URL"] = database_url  # alembic/env.py reads Settings
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    return config


@pytest.fixture(scope="session")
def postgres() -> Iterator[PostgresContainer]:
    try:
        DockerClient().client.ping()
    except Exception as error:  # any failure here means "no usable Docker daemon"
        # CI sets REQUIRE_INTEGRATION_TESTS=1: a missing Docker socket there must
        # fail the run instead of silently skipping half of the suite.
        if os.environ.get("REQUIRE_INTEGRATION_TESTS") == "1":
            pytest.fail(f"Docker is required but not available: {error}")
        pytest.skip("Docker is not available: integration tests need it")
    with PostgresContainer(PGVECTOR_IMAGE, driver="psycopg2") as container:
        yield container


@pytest.fixture(scope="session")
def database_url(postgres: PostgresContainer) -> str:
    url = postgres.get_connection_url()
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture(scope="session")
def app_container(database_url: str) -> Iterator[Container]:
    from apps.main import container

    # Not from the developer's .env: a real ANTHROPIC_API_KEY or TMDB token
    # there would make tests call paid external APIs.
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=database_url,
        api_key=SecretStr(API_KEY),
        anthropic_api_key=None,
        tmdb_api_token=None,
    )
    container.settings.override(providers.Object(settings))
    container.vector_representation_service.override(
        providers.Object(KeywordVectorizer(KEYWORDS, dimensions=VECTOR_DIMENSIONS))
    )
    container.movies_data_service.override(providers.Object(FakeMoviesSource(MOVIES)))
    container.reset_singletons()
    yield container
    container.reset_override()
    container.reset_singletons()


@pytest.fixture
def client(app_container: Container) -> Iterator[TestClient]:
    from apps.main import app

    with TestClient(app, headers={API_KEY_HEADER: API_KEY}) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_tables(database_url: str) -> Iterator[None]:
    yield
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE reviews, users, movie_vector, movie CASCADE"))
    engine.dispose()


def vectorize(client: TestClient, timeout: float = 30) -> dict[str, object]:
    """Start the background vectorization and wait until it finishes."""
    response = client.post("/update-movies-vectors")
    assert response.status_code == 202
    deadline = time.monotonic() + timeout
    while (status := client.get("/movies-vectors/status").json())["state"] == "running":
        assert time.monotonic() < deadline, "vectorization did not finish"
        time.sleep(0.05)
    assert status["state"] == "succeeded", status
    return status
