from apps.movies.core.ports.dto.movie import MovieDTO
from apps.movies.core.ports.queries.movie_vectors_query_service import (
    MovieVectorsQueryService,
)
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.core.ports.requires.text_vectorizer import TextVectorizer


class SearchMovieByDescriptionService:
    def __init__(
        self,
        vector_representation_service: TextVectorizer,
        movie_vectors_query_service: MovieVectorsQueryService,
        movies_query_service: MoviesQueryService,
    ):
        self._vector_representation_service = vector_representation_service
        self._movie_vectors_query_service = movie_vectors_query_service
        self._movies_query_service = movies_query_service

    def find_movies_by_description(
        self, description: str, limit: int = 10
    ) -> list[MovieDTO]:
        vector = self._vector_representation_service.embed_query(description)
        movie_ids = self._movie_vectors_query_service.get_movies_by_embeddings(
            vector=vector, limit=limit
        )
        return self._movies_query_service.get_movies_by_ids(movie_ids)
