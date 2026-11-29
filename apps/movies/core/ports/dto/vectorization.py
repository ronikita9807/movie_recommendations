from datetime import datetime
from enum import StrEnum

from pydantic import ConfigDict

from apps.shared.core.domain.base import BaseDTOModel


class VectorizationProgress(BaseDTOModel):
    total_movies: int
    vectorized_movies: int


class VectorizationState(StrEnum):
    IDLE = "idle"  # not started since the service started
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    STOPPED = "stopped"  # interrupted by a shutdown; a new run resumes


class VectorizationStatusDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "state": "running",
                    "totalMovies": 34886,
                    "vectorizedMovies": 12544,
                    "startedAt": "2026-11-29T20:00:00Z",
                    "finishedAt": None,
                    "error": None,
                }
            ]
        }
    )

    state: VectorizationState
    # Progress is read from the database: correct across restarts and processes.
    total_movies: int
    vectorized_movies: int
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
