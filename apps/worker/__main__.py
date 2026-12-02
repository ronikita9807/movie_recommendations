"""Background worker: the nightly catalog sync (`python -m apps.worker`).

Sleeps until CATALOG_SYNC_AT (CATALOG_SYNC_TIMEZONE), syncs the catalog with
TMDB, then asks the API to compute the missing search vectors: the API process
already holds the embedding model for search, a second copy here would not fit
in the server's memory. A failed run is logged and the next night tries again;
a manual run: `python -m apps.cli sync-catalog`.
"""

import logging
import time
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx

from apps.dependencies import Container
from apps.movies.core.domain.movie import TitleKind
from apps.routers.api.security import API_KEY_HEADER
from apps.shared.settings import WorkerSettings, get_worker_settings
from apps.worker.schedule import next_run

logger = logging.getLogger(__name__)


def sync_catalog(container: Container, settings: WorkerSettings) -> None:
    started = time.monotonic()
    report = container.catalog_sync_service().sync(
        popular={
            TitleKind.MOVIE: settings.catalog_sync_movies,
            TitleKind.SERIES: settings.catalog_sync_series,
        },
        refresh=settings.catalog_refresh_per_run,
    )
    logger.info(
        "Catalog sync done in %.0f min: %s", (time.monotonic() - started) / 60, report
    )
    # New titles and changed overviews have no vectors now; the run in the API
    # only processes those, so it is cheap when nothing changed.
    response = httpx.post(
        f"{settings.api_base_url}/update-movies-vectors",
        headers={API_KEY_HEADER: settings.api_key.get_secret_value()},
        timeout=30,
    )
    response.raise_for_status()
    logger.info("Vectorization started in the API")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = get_worker_settings()
    container = Container()
    container.settings.override(settings)
    timezone = ZoneInfo(settings.catalog_sync_timezone)
    while True:
        run_at = next_run(datetime.now(UTC), settings.catalog_sync_at, timezone)
        logger.info("Next catalog sync at %s", run_at.isoformat())
        while (left := (run_at - datetime.now(UTC)).total_seconds()) > 0:
            time.sleep(min(left, 300))
        try:
            sync_catalog(container, settings)
        except Exception:
            # Top level of the worker: keep running, the next night retries.
            logger.exception("Catalog sync failed")


if __name__ == "__main__":
    main()
