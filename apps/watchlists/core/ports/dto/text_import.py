from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import UUID4, ConfigDict, JsonValue

from apps.movies.core.domain.movie import TitleKind
from apps.shared.core.domain.base import BaseDTOModel
from apps.watchlists.core.domain.text_import import Extractor


@dataclass(frozen=True)
class ExtractedTitle:
    """A title found in the user's text, before matching it to the catalog."""

    # As written in the text
    title: str
    # Original (usually English) title if the extractor knows it
    original_title: str | None = None
    year: int | None = None
    kind: TitleKind | None = None


@dataclass(frozen=True)
class TitleExtraction:
    titles: list[ExtractedTitle] = field(default_factory=list)
    # LLM usage, for the import log (0 for the line parser)
    input_tokens: int = 0
    output_tokens: int = 0


class MatchStatus(StrEnum):
    # One catalog title: added after the user confirms the import
    MATCHED = "matched"
    # Several equally good or only similar titles: the user picks one
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


_CANDIDATE_EXAMPLE: dict[str, JsonValue] = {
    "movieId": "8a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
    "kind": "movie",
    "title": "Titanic",
    "titleRu": "Титаник",
    "releaseYear": 1997,
    "tmdbVotes": 26000,
}


class TitleCandidateDTO(BaseDTOModel):
    model_config = ConfigDict(json_schema_extra={"examples": [_CANDIDATE_EXAMPLE]})

    movie_id: UUID4
    kind: TitleKind
    title: str
    title_ru: str | None
    release_year: int
    # TMDB popularity; None for titles known only from the CSV
    tmdb_votes: int | None


class ImportItemDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "query": "Титаник",
                    "year": 1997,
                    "status": "matched",
                    "candidates": [_CANDIDATE_EXAMPLE],
                    "inList": False,
                }
            ]
        }
    )

    # The title as it was found in the text
    query: str
    year: int | None
    status: MatchStatus
    # matched: exactly one; ambiguous: up to 3, best first; not_found: none
    candidates: list[TitleCandidateDTO]
    # matched title is already in the user's list (it will be skipped)
    in_list: bool


class ImportPreviewDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "items": [
                        {
                            "query": "Титаник",
                            "year": 1997,
                            "status": "matched",
                            "candidates": [_CANDIDATE_EXAMPLE],
                            "inList": False,
                        }
                    ],
                    "extractor": "claude",
                    "llmLimitReached": False,
                }
            ]
        }
    )

    items: list[ImportItemDTO]
    extractor: Extractor
    # Claude imports for the last 24 hours are used up: parsed line by line
    llm_limit_reached: bool


class WatchlistBulkAddedDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"added": 12, "skipped": 2}]}
    )

    added: int
    # Already in the list: kept with their current status
    skipped: int
