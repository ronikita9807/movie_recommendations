import pytest

from apps.movies.core.service.movies_save_service import MoviesSaveService
from apps.shared.core.exceptions import ConflictError
from apps.tests.fakes import (
    FakeMoviesSource,
    FakeTransactionManager,
    InMemoryMoviesRepository,
    InMemoryMovieVectorsRepository,
)

MOVIE: dict[str, str | int] = {
    "release_year": 1997,
    "title": "Titanic",
    "origin": "American",
    "director": "James Cameron",
    "cast": "Leonardo DiCaprio",
    "genre": "drama",
    "wiki_page": "https://en.wikipedia.org/wiki/Titanic_(1997_film)",
    "plot": "ship love",
}


def _service() -> tuple[MoviesSaveService, InMemoryMoviesRepository]:
    transactions = FakeTransactionManager()
    repo = InMemoryMoviesRepository(transactions)
    service = MoviesSaveService(
        movies_repo=repo,
        movie_vectors_repo=InMemoryMovieVectorsRepository(transactions),
        movies_data_service=FakeMoviesSource([MOVIE]),
        transactions=transactions,
    )
    return service, repo


def test_update_movies_empty_catalog_loads_movies() -> None:
    service, repo = _service()

    service.update_movies()

    assert [movie.title for movie in repo.movies.values()] == ["Titanic"]


def test_update_movies_loaded_catalog_raises_conflict() -> None:
    service, repo = _service()
    service.update_movies()

    with pytest.raises(ConflictError):
        service.update_movies()

    assert len(repo.movies) == 1


def test_update_movies_locks_catalog_before_checking() -> None:
    service, repo = _service()

    service.update_movies()

    assert repo.locked
