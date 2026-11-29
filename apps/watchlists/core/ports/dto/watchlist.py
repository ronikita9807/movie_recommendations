from datetime import datetime

from pydantic import UUID4, ConfigDict, JsonValue

from apps.shared.core.domain.base import BaseDTOModel
from apps.watchlists.core.domain.watchlist_entry import WatchStatus

_ITEM_EXAMPLE: dict[str, JsonValue] = {
    "movieId": "8a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
    "title": "Titanic",
    "releaseYear": 1997,
    "genre": "drama",
    "status": "watched",
    "addedAt": "2026-11-29T20:00:00Z",
    "updatedAt": "2026-11-29T21:00:00Z",
    "myScore": 9,
}


class WatchlistItemDTO(BaseDTOModel):
    model_config = ConfigDict(json_schema_extra={"examples": [_ITEM_EXAMPLE]})

    movie_id: UUID4
    title: str
    release_year: int
    genre: str
    status: WatchStatus
    added_at: datetime
    updated_at: datetime
    # The user's own score from reviews, if they rated the movie.
    my_score: int | None


class WatchlistPageDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"items": [_ITEM_EXAMPLE], "total": 1}]}
    )

    items: list[WatchlistItemDTO]
    # All entries matching the filter, for paging.
    total: int
