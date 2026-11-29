import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from apps.movies.core.ports.dto.vectorization import (
    VectorizationState,
    VectorizationStatusDTO,
)
from apps.movies.core.ports.queries.movie_vectors_query_service import (
    MovieVectorsQueryService,
)
from apps.movies.core.service.movie_vectors_generation_service import (
    MovieVectorsGenerationService,
)
from apps.shared.core.exceptions import ConflictError

logger = logging.getLogger(__name__)


class VectorizationJob:
    """Runs movie vectorization (an hour or more) in a background thread.

    One run at a time per process. The state lives in memory: after a restart
    it is "idle" again, while the progress (read from the database) is kept and
    a new run continues with the movies that have no vector yet.
    """

    def __init__(
        self,
        # A factory, not the service: building it loads the embedding model
        # (and downloads it on first use), which belongs in the background
        # thread, not in the request that starts the job.
        generation_service_factory: Callable[[], MovieVectorsGenerationService],
        movie_vectors_query_service: MovieVectorsQueryService,
    ) -> None:
        self._generation_service_factory = generation_service_factory
        self._query_service = movie_vectors_query_service
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = VectorizationState.IDLE
        self._started_at: datetime | None = None
        self._finished_at: datetime | None = None
        self._error: str | None = None

    def start(self) -> VectorizationStatusDTO:
        """Start a run unless one is already running; return the status."""
        with self._lock:
            if self._state is not VectorizationState.RUNNING:
                self._stop.clear()
                self._state = VectorizationState.RUNNING
                self._started_at = datetime.now(UTC)
                self._finished_at = None
                self._error = None
                thread = threading.Thread(
                    target=self._run, name="movie-vectorization", daemon=True
                )
                self._thread = thread
                thread.start()
        return self.status()

    def status(self) -> VectorizationStatusDTO:
        # State first, then progress: a run commits its last batch before it
        # switches to "succeeded", so a finished state is never paired with
        # progress read before that commit.
        with self._lock:
            state = self._state
            started_at, finished_at = self._started_at, self._finished_at
            error = self._error
        progress = self._query_service.get_progress()
        return VectorizationStatusDTO(
            state=state,
            total_movies=progress.total_movies,
            vectorized_movies=progress.vectorized_movies,
            started_at=started_at,
            finished_at=finished_at,
            error=error,
        )

    def run_while_idle(self, action: Callable[[], None]) -> None:
        """Run `action` (e.g. a delete) unless vectorization is running.

        Holds the job lock: a run cannot start between the check and the
        action and write vectors for data that is being deleted.
        """
        with self._lock:
            if self._state is VectorizationState.RUNNING:
                raise ConflictError(
                    "Movie vectorization is running; wait until it finishes "
                    "(GET /movies-vectors/status)"
                )
            action()

    def stop(self, timeout: float | None = None) -> None:
        """Ask the run to stop after the current batch and wait for it."""
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def _run(self) -> None:
        state = VectorizationState.SUCCEEDED
        error = None
        try:
            generation_service = self._generation_service_factory()
            saved = generation_service.create_vectorized_representation(
                should_stop=self._stop.is_set
            )
            if self._stop.is_set():
                state = VectorizationState.STOPPED
            logger.info("Movie vectorization %s: %d vectors saved", state, saved)
        except Exception as exc:
            state = VectorizationState.FAILED
            error = f"{type(exc).__name__}: {exc}"
            logger.exception("Movie vectorization failed")
        with self._lock:
            self._state = state
            self._error = error
            self._finished_at = datetime.now(UTC)
