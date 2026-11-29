from apps.movies.core.ports.requires.movie_vectors_repo import MovieVectorsRepository
from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.core.ports.requires.movies_source import MoviesSource
from apps.shared.core.exceptions import ConflictError
from apps.shared.core.ports.transactions import TransactionManager


class MoviesSaveService:
    def __init__(
        self,
        movies_repo: MoviesRepository,
        movie_vectors_repo: MovieVectorsRepository,
        movies_data_service: MoviesSource,
        transactions: TransactionManager,
    ) -> None:
        self._movie_vectors_repo = movie_vectors_repo
        self._movies_data_service = movies_data_service
        self._movies_repo = movies_repo
        self._transactions = transactions

    def update_movies(self) -> None:
        # Movies have no natural unique key in the dataset (wiki links and even
        # title+year+origin repeat), so a reload cannot be deduplicated: refuse it.
        with self._transactions.transaction():
            # Without the lock two concurrent loads both see an empty table and
            # both insert the whole catalog. With it the second one waits, then
            # sees the committed movies and gets the conflict.
            self._movies_repo.lock_catalog()
            if self._movies_repo.has_any():
                raise ConflictError(
                    "Movies catalog is already loaded; "
                    "delete it with DELETE /movies before loading again"
                )
            self._movies_repo.save(self._movies_data_service.get_movies_data())

    def delete_movies(self) -> None:
        with self._transactions.transaction():
            self._movies_repo.delete()

    def delete_movies_vectors(self) -> None:
        # Here and not in MovieVectorsGenerationService: building that service
        # loads the embedding model, which deleting does not need.
        with self._transactions.transaction():
            self._movie_vectors_repo.delete()
