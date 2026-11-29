import pytest

from apps import cli
from apps.dependencies import Container

pytestmark = pytest.mark.integration


def test_cli_loads_and_vectorizes_movies(
    app_container: Container, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["load-movies"], container=app_container) == 0
    assert cli.main(["vectorize"], container=app_container) == 0

    out = capsys.readouterr().out
    assert "Movies loaded: 4" in out
    assert "4/4 (100%)" in out
    assert "Done: 4 vectors" in out
    progress = app_container.movie_vectors_query_service().get_progress()
    assert progress.vectorized_movies == progress.total_movies == 4


def test_cli_vectorize_with_nothing_to_do_does_not_load_model(
    app_container: Container, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["vectorize"], container=app_container) == 0

    assert "to do: 0" in capsys.readouterr().out


def test_cli_load_movies_twice_reports_conflict(
    app_container: Container, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["load-movies"], container=app_container)

    assert cli.main(["load-movies"], container=app_container) == 1
    assert "already loaded" in capsys.readouterr().err
