"""Maintenance commands, without the HTTP API.

    uv run python -m apps.cli load-movies   # CSV -> movie table (once)
    uv run python -m apps.cli vectorize     # embeddings for movies without them
    uv run python -m apps.cli import-tmdb --movies 20000 --series 10000
                                            # popular titles from TMDB (re-run safe)
    uv run python -m apps.cli sync-catalog  # what the worker does nightly

Settings come from the environment / .env, like the API. `vectorize` runs in
the foreground and prints progress; Ctrl+C keeps the saved batches and the
next run continues from there.
"""

import argparse
import sys
import time

from apps.dependencies import Container
from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.service.catalog_import_service import ImportStats
from apps.shared.core.exceptions import AppError


def load_movies(container: Container, args: argparse.Namespace) -> None:
    container.movies_save_service().update_movies()
    total = container.movie_vectors_query_service().get_progress().total_movies
    print(f"Movies loaded: {total}")


def vectorize(container: Container, args: argparse.Namespace) -> None:
    progress = container.movie_vectors_query_service().get_progress()
    remaining = progress.total_movies - progress.vectorized_movies
    print(
        f"Movies: {progress.total_movies}, already vectorized: "
        f"{progress.vectorized_movies}, to do: {remaining}"
    )
    if remaining == 0:
        return
    print("Loading the embedding model (downloaded on first use, ~1.2 GB)...")
    generation_service = container.movie_vectors_generation_service()
    started = time.monotonic()

    def report(saved: int) -> None:
        elapsed = time.monotonic() - started
        eta = elapsed / saved * (remaining - saved)
        print(
            f"  {saved}/{remaining} ({saved / remaining:.0%}), "
            f"{elapsed / 60:.0f} min elapsed, ~{eta / 60:.0f} min left",
            flush=True,
        )

    saved = generation_service.create_vectorized_representation(on_batch_saved=report)
    print(f"Done: {saved} vectors in {(time.monotonic() - started) / 60:.1f} min")


def _import_kind(container: Container, kind: TitleKind, limit: int) -> None:
    print(f"Importing the {limit} most popular {kind} titles from TMDB...")
    started = time.monotonic()

    def report(stats: ImportStats) -> None:
        minutes = (time.monotonic() - started) / 60
        print(f"  {stats.total}/{limit}, {minutes:.0f} min", flush=True)

    stats = container.catalog_import_service().import_popular(
        kind, limit, on_batch=report
    )
    print(
        f"Done {kind}: {stats.created} new, {stats.linked} linked to CSV movies, "
        f"{stats.updated} refreshed"
    )


def import_tmdb(container: Container, args: argparse.Namespace) -> None:
    if args.movies > 0:
        _import_kind(container, TitleKind.MOVIE, args.movies)
    if args.series > 0:
        _import_kind(container, TitleKind.SERIES, args.series)
    print("New titles get search vectors with: python -m apps.cli vectorize")


def sync_catalog(container: Container, args: argparse.Namespace) -> None:
    settings = container.settings()
    print("Syncing the catalog with TMDB (new popular titles, oldest refreshed)...")
    report = container.catalog_sync_service().sync(
        popular={
            TitleKind.MOVIE: settings.catalog_sync_movies,
            TitleKind.SERIES: settings.catalog_sync_series,
        },
        refresh=settings.catalog_refresh_per_run,
    )
    print(f"Done: {report}")
    print("New titles get search vectors with: python -m apps.cli vectorize")


COMMANDS = {
    "load-movies": load_movies,
    "vectorize": vectorize,
    "import-tmdb": import_tmdb,
    "sync-catalog": sync_catalog,
}


def main(argv: list[str] | None = None, container: Container | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m apps.cli")
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument(
        "--movies", type=int, default=20000, help="import-tmdb: number of movies"
    )
    parser.add_argument(
        "--series", type=int, default=10000, help="import-tmdb: number of series"
    )
    args = parser.parse_args(argv)
    container = container or Container()
    try:
        COMMANDS[args.command](container, args)
    except AppError as error:  # e.g. the catalog is already loaded
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted: saved batches are kept, run again to continue.")
        return 130
    finally:
        container.db().dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
