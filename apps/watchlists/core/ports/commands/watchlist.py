from typing import Annotated

from pydantic import UUID4, ConfigDict, Field

from apps.reviews.core.domain.review import ReviewScore
from apps.shared.core.ports.commands import PublicCommand
from apps.watchlists.core.domain.watchlist_entry import WatchStatus


class WatchlistStatusPublicCommand(PublicCommand):
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "planned"}]})

    status: WatchStatus


class RatingPublicCommand(PublicCommand):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"score": 9}, {"score": 7, "text": "Long"}]}
    )

    score: ReviewScore
    # None keeps the text of an existing review.
    text: Annotated[str, Field(min_length=1, max_length=4000)] | None = None


# Telegram messages are at most 4096 characters.
MAX_IMPORT_TEXT_LENGTH = 4096
# Same as the import cap: all titles of one import are added at once.
MAX_BULK_MOVIES = 400


class WatchlistImportPublicCommand(PublicCommand):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "text": "1. Титаник (1997) — 9/10\nBreaking Bad\nДюна",
                    "status": "watched",
                }
            ]
        }
    )

    text: Annotated[
        str, Field(min_length=1, max_length=MAX_IMPORT_TEXT_LENGTH, pattern=r"\S")
    ]
    # Every found title is added with it
    status: WatchStatus


class WatchlistBulkAddPublicCommand(PublicCommand):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "movieIds": ["8a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d"],
                    "status": "planned",
                }
            ]
        }
    )

    movie_ids: Annotated[list[UUID4], Field(min_length=1, max_length=MAX_BULK_MOVIES)]
    status: WatchStatus
