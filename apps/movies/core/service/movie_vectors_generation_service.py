from itertools import batched

from apps.movies.core.domain.movie_vector import MovieVector
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.core.ports.requires.movie_vectors_repo import MovieVectorsRepository
from apps.movies.core.ports.requires.text_vectorizer import TextVectorizer
from apps.shared.core.ports.transactions import TransactionManager

# Movies per write transaction (and per vectorizer call).
BATCH_SIZE = 256


class MovieVectorsGenerationService:
    def __init__(
        self,
        movie_vectors_repo: MovieVectorsRepository,
        movies_query_service: MoviesQueryService,
        vector_representation_service: TextVectorizer,
        transactions: TransactionManager,
    ) -> None:
        self._movies_query_service = movies_query_service
        self._movie_vectors_repo = movie_vectors_repo
        self._vector_representation_service = vector_representation_service
        self._transactions = transactions

    def create_vectorized_representation(self) -> None:
        # Only movies without a vector are processed, so a repeated run is a
        # no-op and an interrupted one (a full run takes hours on a CPU) resumes.
        # Vectorization is CPU-bound and slow: compute each batch outside of any
        # transaction and write it in its own short one, so no DB connection is
        # held while the model is running.
        movies = self._movies_query_service.get_movies_without_vectors()
        for movies_batch in batched(movies, BATCH_SIZE, strict=False):
            embeddings = self._vector_representation_service.embed_documents(
                [movie.plot for movie in movies_batch]
            )
            vectors = [
                MovieVector(movie_id=movie.movie_id, vector=embedding)
                for movie, embedding in zip(movies_batch, embeddings, strict=True)
            ]
            with self._transactions.transaction():
                self._movie_vectors_repo.save(vectors)

    def delete_movies_vectors(self) -> None:
        with self._transactions.transaction():
            self._movie_vectors_repo.delete()
