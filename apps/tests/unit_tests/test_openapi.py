from typing import Any

import pytest
from pydantic import BaseModel

from apps.main import app
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.movies.core.ports.dto.vectorization import VectorizationStatusDTO
from apps.reviews.core.ports.commands.review import ReviewPublicCommand
from apps.reviews.core.ports.commands.review_delete_command import (
    ReviewDeletePublicCommand,
)
from apps.reviews.core.ports.dto.review import ReviewDTO
from apps.users.core.ports.commands.telegram_account import (
    TelegramInvitePublicCommand,
    TelegramLoginPublicCommand,
)
from apps.users.core.ports.commands.user import UserPublicCommand
from apps.users.core.ports.dto.telegram_account import (
    TelegramAccountDTO,
    TelegramLoginDTO,
)
from apps.users.core.ports.dto.user import UserDTO
from apps.watchlists.core.ports.commands.watchlist import (
    RatingPublicCommand,
    WatchlistBulkAddPublicCommand,
    WatchlistImportPublicCommand,
    WatchlistStatusPublicCommand,
)
from apps.watchlists.core.ports.dto.text_import import (
    ImportItemDTO,
    ImportPreviewDTO,
    TitleCandidateDTO,
    WatchlistBulkAddedDTO,
)
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO

MODELS_WITH_EXAMPLES: list[type[BaseModel]] = [
    UserPublicCommand,
    ReviewPublicCommand,
    ReviewDeletePublicCommand,
    MovieDTO,
    ReviewDTO,
    UserDTO,
    VectorizationStatusDTO,
    TelegramInvitePublicCommand,
    TelegramLoginPublicCommand,
    TelegramAccountDTO,
    TelegramLoginDTO,
    WatchlistStatusPublicCommand,
    RatingPublicCommand,
    WatchlistItemDTO,
    WatchlistPageDTO,
    WatchlistImportPublicCommand,
    WatchlistBulkAddPublicCommand,
    TitleCandidateDTO,
    ImportItemDTO,
    ImportPreviewDTO,
    WatchlistBulkAddedDTO,
]


def _operations() -> list[tuple[str, str, dict[str, Any]]]:
    paths: dict[str, dict[str, dict[str, Any]]] = app.openapi()["paths"]
    return [
        (path, method, operation)
        for path, methods in paths.items()
        for method, operation in methods.items()
    ]


@pytest.mark.parametrize(
    ("path", "method", "operation"), _operations(), ids=lambda v: str(v)[:40]
)
def test_every_operation_has_summary(
    path: str, method: str, operation: dict[str, Any]
) -> None:
    assert operation.get("summary"), f"{method.upper()} {path} has no summary"


@pytest.mark.parametrize("model", MODELS_WITH_EXAMPLES, ids=lambda m: m.__name__)
def test_model_examples_pass_model_validation(model: type[BaseModel]) -> None:
    examples = model.model_json_schema().get("examples")

    assert examples, f"{model.__name__} has no examples"
    for example in examples:
        model.model_validate(example)


def test_all_schemas_with_examples_are_covered() -> None:
    schemas: dict[str, dict[str, Any]] = app.openapi()["components"]["schemas"]
    with_examples = {name for name, schema in schemas.items() if "examples" in schema}

    assert with_examples <= {model.__name__ for model in MODELS_WITH_EXAMPLES}


def test_description_in_path_routes_are_deprecated() -> None:
    paths = app.openapi()["paths"]

    assert paths["/movies/by_desription/{description}"]["get"]["deprecated"] is True
    assert paths["/movies/by_description/{description}"]["get"]["deprecated"] is True
    assert "deprecated" not in paths["/movies/search"]["get"]


@pytest.mark.parametrize(
    ("path", "method", "operation"), _operations(), ids=lambda v: str(v)[:40]
)
def test_every_operation_requires_api_key(
    path: str, method: str, operation: dict[str, Any]
) -> None:
    assert operation.get("security") == [{"APIKeyHeader": []}], (
        f"{method.upper()} {path} is not protected by the API key"
    )
