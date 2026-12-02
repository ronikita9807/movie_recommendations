from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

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


@dataclass(frozen=True)
class TitleChoice:
    """A title from the user's list with several possible catalog titles."""

    title: ExtractedTitle
    candidates: list[TitleCandidateDTO]


@dataclass(frozen=True)
class TitleResolution:
    # Per choice, in the same order: the chosen movie or None (none fits)
    chosen: list[UUID | None]
    input_tokens: int = 0
    output_tokens: int = 0


class WatchlistImportResultDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "added": [_CANDIDATE_EXAMPLE],
                    "alreadyInList": [],
                    "notFound": ["Папик"],
                    "extractor": "claude",
                    "llmLimitReached": False,
                }
            ]
        }
    )

    # Added with the requested status, in the order of the list
    added: list[TitleCandidateDTO]
    # Were in the list already: kept with their status
    already_in_list: list[TitleCandidateDTO]
    # Titles as written that matched nothing in the catalog
    not_found: list[str]
    extractor: Extractor
    # Claude imports for the last 24 hours are used up: parsed without it
    llm_limit_reached: bool


class WatchlistBulkAddedDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"added": 12, "skipped": 2}]}
    )

    added: int
    # Already in the list: kept with their current status
    skipped: int
