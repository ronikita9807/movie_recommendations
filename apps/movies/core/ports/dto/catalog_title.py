from pydantic import BaseModel, ConfigDict

from apps.movies.core.domain.movie import TitleKind


class CatalogTitle(BaseModel):
    """A movie or series as an external catalog (TMDB) describes it."""

    model_config = ConfigDict(frozen=True)

    kind: TitleKind
    tmdb_id: int
    title: str  # English title
    original_title: str
    release_year: int
    overview: str | None  # English
    title_ru: str | None
    overview_ru: str | None
    genres: list[str]
    # Director(s) of a movie, creator(s) of a series
    directors: list[str]
    cast: list[str]
    imdb_id: str | None
    rating: float | None
    votes: int | None
    seasons_count: int | None
