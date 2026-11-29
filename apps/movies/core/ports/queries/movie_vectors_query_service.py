from typing import Protocol
from uuid import UUID

from apps.movies.core.ports.dto.vectorization import VectorizationProgress


class MovieVectorsQueryService(Protocol):
    def get_movies_by_embeddings(
        self, vector: list[float], limit: int
    ) -> list[UUID]: ...

    def get_progress(self) -> VectorizationProgress: ...
