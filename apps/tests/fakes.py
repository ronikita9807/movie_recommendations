"""In-memory fakes implementing the ports, for service tests without a DB."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from uuid import UUID

from apps.movies.core.domain.movie import Movie
from apps.movies.core.domain.movie_vector import MovieVector
from apps.movies.core.ports.dto.movie import MovieDTO, MovieShortDTO
from apps.reviews.core.domain.review import Review
from apps.shared.core.exceptions import NotFoundError


class FakeTransactionManager:
    def __init__(self) -> None:
        self.started = 0
        self.committed = 0
        self.active = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.started += 1
        self.active = True
        try:
            yield
            self.committed += 1
        finally:
            self.active = False


class KeywordVectorizer:
    """Deterministic stand-in for word2vec: one dimension per known keyword.

    A constant component keeps every vector non-zero (cosine distance to a zero
    vector is undefined).
    """

    def __init__(self, keywords: list[str], dimensions: int) -> None:
        self._keywords = keywords
        self._dimensions = dimensions

    def get_representation(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        words = text.lower().split()
        for index, keyword in enumerate(self._keywords):
            vector[index] = float(words.count(keyword))
        vector[-1] = 0.1
        return vector


class FakeMoviesSource:
    def __init__(self, movies: list[dict[str, str | int]]) -> None:
        self._movies = movies

    def get_movies_data(self) -> list[Movie]:
        # New domain objects (and ids) on every call, like reading the CSV again.
        return [Movie.model_validate(movie) for movie in self._movies]


class InMemoryMoviesRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.movies: dict[UUID, Movie] = {}

    def get_by_id(self, movie_id: UUID) -> Movie | None:
        return self.movies.get(movie_id)

    def get_all_movies(self, batch_size: int) -> Iterable[Movie]:
        return list(self.movies.values())

    def has_any(self) -> bool:
        return bool(self.movies)

    def save(self, movies: list[Movie]) -> None:
        assert self._transactions.active, "save() must run inside a transaction"
        self.movies.update({movie.movie_id: movie for movie in movies})

    def delete(self) -> None:
        self.movies.clear()


class InMemoryMovieVectorsRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.saved_batches: list[list[MovieVector]] = []

    def get_by_id(self, movie_id: UUID) -> MovieVector | None:
        return next(
            (
                v
                for batch in self.saved_batches
                for v in batch
                if v.movie_id == movie_id
            ),
            None,
        )

    def save(self, movie_vectors: list[MovieVector]) -> None:
        assert self._transactions.active, "save() must run inside a transaction"
        self.saved_batches.append(list(movie_vectors))

    def delete(self) -> None:
        self.saved_batches.clear()


class StaticMoviesQueryService:
    def __init__(self, without_vectors: list[MovieShortDTO]) -> None:
        self._without_vectors = without_vectors

    def get_movies_by_ids(self, movie_ids: list[UUID]) -> list[MovieDTO]:
        return []

    def get_movies_without_vectors(self) -> list[MovieShortDTO]:
        return self._without_vectors

    def find_by_name(self, name: str) -> list[MovieDTO]:
        return []


class InMemoryReviewsRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.reviews: dict[tuple[UUID, UUID], Review] = {}

    def get(self, user_id: UUID, movie_id: UUID) -> Review | None:
        review = self.reviews.get((user_id, movie_id))
        return review.model_copy() if review else None

    def add(self, review: Review) -> None:
        assert self._transactions.active, "add() must run inside a transaction"
        self.reviews[(review.user_id, review.movie_id)] = review

    def update(self, review: Review) -> None:
        assert self._transactions.active, "update() must run inside a transaction"
        key = (review.user_id, review.movie_id)
        if key not in self.reviews:
            raise NotFoundError("Review not found")
        self.reviews[key] = review

    def delete_one(self, user_id: UUID, movie_id: UUID) -> bool:
        return self.reviews.pop((user_id, movie_id), None) is not None

    def delete(self) -> None:
        self.reviews.clear()
