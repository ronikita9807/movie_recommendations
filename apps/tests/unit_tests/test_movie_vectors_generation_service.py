from uuid import uuid4

from apps.movies.core.ports.dto.movie import MovieShortDTO
from apps.movies.core.service.movie_vectors_generation_service import (
    BATCH_SIZE,
    MovieVectorsGenerationService,
)
from apps.tests.fakes import (
    FakeTransactionManager,
    InMemoryMovieVectorsRepository,
    KeywordVectorizer,
    StaticMoviesQueryService,
)


def _movies(count: int) -> list[MovieShortDTO]:
    return [
        MovieShortDTO(movie_id=uuid4(), title=f"Movie {i}", plot="ship at sea")
        for i in range(count)
    ]


def _service(
    movies: list[MovieShortDTO],
) -> tuple[
    MovieVectorsGenerationService,
    InMemoryMovieVectorsRepository,
    FakeTransactionManager,
]:
    transactions = FakeTransactionManager()
    vectors_repo = InMemoryMovieVectorsRepository(transactions)
    service = MovieVectorsGenerationService(
        movie_vectors_repo=vectors_repo,
        movies_query_service=StaticMoviesQueryService(movies),
        vector_representation_service=KeywordVectorizer(["ship"], dimensions=3),
        transactions=transactions,
    )
    return service, vectors_repo, transactions


def test_create_vectors_writes_each_batch_in_own_transaction() -> None:
    movies = _movies(2 * BATCH_SIZE + 50)
    service, vectors_repo, transactions = _service(movies)

    service.create_vectorized_representation()

    assert [len(batch) for batch in vectors_repo.saved_batches] == [
        BATCH_SIZE,
        BATCH_SIZE,
        50,
    ]
    assert transactions.started == transactions.committed == 3
    saved_ids = [v.movie_id for batch in vectors_repo.saved_batches for v in batch]
    assert saved_ids == [movie.movie_id for movie in movies]
    assert vectors_repo.saved_batches[0][0].vector == [1.0, 0.0, 0.1]


def test_create_vectors_nothing_to_do_opens_no_transaction() -> None:
    service, vectors_repo, transactions = _service([])

    service.create_vectorized_representation()

    assert vectors_repo.saved_batches == []
    assert transactions.started == 0
