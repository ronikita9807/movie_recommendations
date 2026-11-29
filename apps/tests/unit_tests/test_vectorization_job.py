import threading
from collections.abc import Callable, Iterator

import pytest

from apps.movies.core.ports.dto.vectorization import (
    VectorizationProgress,
    VectorizationState,
)
from apps.movies.core.service.movie_vectors_generation_service import (
    MovieVectorsGenerationService,
)
from apps.movies.core.service.vectorization_job import VectorizationJob
from apps.shared.core.exceptions import ConflictError


class StaticProgress:
    def get_movies_by_embeddings(self, vector: list[float], limit: int) -> list:
        return []

    def get_progress(self) -> VectorizationProgress:
        return VectorizationProgress(total_movies=10, vectorized_movies=3)


class ControlledGeneration:
    """Generation service stand-in: blocks until released, then ends as told."""

    def __init__(self, error: Exception | None = None) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.runs = 0
        self._error = error

    def create_vectorized_representation(
        self, should_stop: Callable[[], bool] = lambda: False
    ) -> int:
        self.runs += 1
        self.started.set()
        while not self.release.wait(0.01):
            if should_stop():
                return 0
        if self._error:
            raise self._error
        return 7


@pytest.fixture
def generation() -> Iterator[ControlledGeneration]:
    generation = ControlledGeneration()
    yield generation
    generation.release.set()


def _job(generation: ControlledGeneration) -> VectorizationJob:
    return VectorizationJob(
        generation_service_factory=lambda: generation,  # type: ignore[return-value,arg-type]
        movie_vectors_query_service=StaticProgress(),
    )


def test_status_before_start_is_idle_with_progress_from_db(
    generation: ControlledGeneration,
) -> None:
    status = _job(generation).status()

    assert status.state is VectorizationState.IDLE
    assert (status.total_movies, status.vectorized_movies) == (10, 3)
    assert status.started_at is None


def test_start_runs_in_background_and_succeeds(
    generation: ControlledGeneration,
) -> None:
    job = _job(generation)

    status = job.start()

    assert status.state is VectorizationState.RUNNING
    assert status.started_at is not None
    generation.release.set()
    job._thread.join(5)  # type: ignore[union-attr]
    finished = job.status()
    assert finished.state is VectorizationState.SUCCEEDED
    assert finished.finished_at is not None
    assert finished.error is None


def test_start_while_running_does_not_start_another(
    generation: ControlledGeneration,
) -> None:
    job = _job(generation)
    job.start()
    generation.started.wait(5)

    assert job.start().state is VectorizationState.RUNNING
    assert generation.runs == 1


def test_run_while_idle_refuses_only_while_running(
    generation: ControlledGeneration,
) -> None:
    job = _job(generation)
    calls: list[str] = []
    job.run_while_idle(lambda: calls.append("idle"))
    job.start()

    with pytest.raises(ConflictError):
        job.run_while_idle(lambda: calls.append("running"))

    generation.release.set()
    job._thread.join(5)  # type: ignore[union-attr]
    job.run_while_idle(lambda: calls.append("finished"))
    assert calls == ["idle", "finished"]


def test_failure_is_reported_in_status() -> None:
    generation = ControlledGeneration(error=RuntimeError("model download failed"))
    generation.release.set()
    job = _job(generation)

    job.start()
    job._thread.join(5)  # type: ignore[union-attr]

    status = job.status()
    assert status.state is VectorizationState.FAILED
    assert status.error == "RuntimeError: model download failed"


def test_stop_interrupts_run_and_a_new_start_runs_again(
    generation: ControlledGeneration,
) -> None:
    job = _job(generation)
    job.start()
    generation.started.wait(5)

    job.stop(timeout=5)

    assert job.status().state is VectorizationState.STOPPED
    job.start()
    assert generation.runs == 2


def test_generation_service_is_built_in_the_background_thread() -> None:
    built_in: list[str] = []

    def factory() -> MovieVectorsGenerationService:
        built_in.append(threading.current_thread().name)
        generation = ControlledGeneration()
        generation.release.set()
        return generation  # type: ignore[return-value]

    job = VectorizationJob(
        generation_service_factory=factory,
        movie_vectors_query_service=StaticProgress(),
    )
    assert built_in == []  # creating the job does not load the model

    job.start()
    job._thread.join(5)  # type: ignore[union-attr]

    assert built_in == ["movie-vectorization"]
