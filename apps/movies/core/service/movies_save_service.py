from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.movies.core.service.data_service import MoviesDataService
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
        movies = self._movies_data_service.get_movies_data()
        with self._transactions.transaction():
            self._movies_repo.save(movies)

    def delete_movies(self) -> None:
        with self._transactions.transaction():
            self._movies_repo.delete()
