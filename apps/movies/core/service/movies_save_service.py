from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.core.service.data_service import MoviesDataService
from apps.shared.core.exceptions import ConflictError
from apps.shared.core.ports.transactions import TransactionManager


class MoviesSaveService:
    def __init__(
        self,
        movies_repo: MoviesRepository,
        movies_data_service: MoviesDataService,
        transactions: TransactionManager,
    ) -> None:
        self._movies_data_service = movies_data_service
        self._movies_repo = movies_repo
        self._transactions = transactions

    def update_movies(self) -> None:
        # Movies have no natural unique key in the dataset (wiki links and even
        # title+year+origin repeat), so a reload cannot be deduplicated: refuse it.
        with self._transactions.transaction():
            if self._movies_repo.has_any():
                raise ConflictError(
                    "Movies catalog is already loaded; "
                    "delete it with DELETE /movies before loading again"
                )
            self._movies_repo.save(self._movies_data_service.get_movies_data())

    def delete_movies(self) -> None:
        with self._transactions.transaction():
            self._movies_repo.delete()
