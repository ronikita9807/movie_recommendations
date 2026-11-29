from typing import Annotated

from pydantic import ConfigDict, Field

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
