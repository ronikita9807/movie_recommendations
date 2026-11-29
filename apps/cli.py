"""Maintenance commands, without the HTTP API.

    uv run python -m apps.cli load-movies   # CSV -> movie table (once)
    uv run python -m apps.cli vectorize     # embeddings for movies without them

Settings come from the environment / .env, like the API. `vectorize` runs in
the foreground and prints progress; Ctrl+C keeps the saved batches and the
next run continues from there.
"""

import argparse
import sys
import time

from apps.dependencies import Container
from apps.shared.core.exceptions import AppError


def load_movies(container: Container) -> None:
    container.movies_save_service().update_movies()
    total = container.movie_vectors_query_service().get_progress().total_movies
    print(f"Movies loaded: {total}")


def vectorize(container: Container) -> None:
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


COMMANDS = {"load-movies": load_movies, "vectorize": vectorize}


def main(argv: list[str] | None = None, container: Container | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m apps.cli")
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args(argv)
    container = container or Container()
    try:
        COMMANDS[args.command](container)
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
