from datetime import datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import UUID4, Field

from apps.shared.core.domain.base import BaseDomainModel


class TitleKind(StrEnum):
    MOVIE = "movie"
    SERIES = "series"


class Movie(BaseDomainModel):
    """A title of the catalog: a movie or a series.

    Titles come from the Wikipedia CSV dataset (movies only, with long plots)
    and from TMDB. A CSV movie matched with TMDB keeps its plot and gets the
    TMDB fields; a title imported from TMDB alone has no CSV-only fields.
    """

    movie_id: UUID4 = Field(default_factory=uuid4, exclude=True)
    kind: TitleKind = TitleKind.MOVIE
    release_year: int
    title: str
    origin: str | None = None
    director: str | None = None
    cast: str | None = None
    genre: str | None = None
    wiki_page: str | None = None
    # English text the search vector is built from: the Wikipedia plot for CSV
    # movies, the TMDB overview otherwise. None: the title is not searchable by
    # description.
    plot: str | None = None
    tmdb_id: int | None = None
    imdb_id: str | None = None
    title_ru: str | None = None
    overview_ru: str | None = None
    tmdb_rating: float | None = None
    tmdb_votes: int | None = None
    seasons_count: int | None = None
    # TMDB terms allow caching their data for up to 6 months: titles older than
    # that must be refreshed or removed.
    tmdb_synced_at: datetime | None = None
