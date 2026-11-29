from pydantic import UUID4, ConfigDict

from apps.movies.core.domain.movie import TitleKind
from apps.shared.core.domain.base import BaseDTOModel


class MovieDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "movieId": "8a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
                    "kind": "movie",
                    "releaseYear": 1997,
                    "title": "Titanic",
                    "titleRu": "Титаник",
                    "origin": "American",
                    "director": "James Cameron",
                    "cast": "Leonardo DiCaprio, Kate Winslet",
                    "genre": "drama",
                    "wikiPage": "https://en.wikipedia.org/wiki/Titanic_(1997_film)",
                    "plot": "A love story aboard the ill-fated RMS Titanic...",
                    "overviewRu": "История любви на борту «Титаника»...",
                    "tmdbId": 597,
                    "imdbId": "tt0120338",
                    "tmdbRating": 7.9,
                    "seasonsCount": None,
                }
            ]
        }
    )

    movie_id: UUID4
    kind: TitleKind
    release_year: int
    title: str
    title_ru: str | None
    origin: str | None
    director: str | None
    cast: str | None
    genre: str | None
    wiki_page: str | None
    plot: str | None
    overview_ru: str | None
    tmdb_id: int | None
    imdb_id: str | None
    tmdb_rating: float | None
    seasons_count: int | None


class MovieShortDTO(BaseDTOModel):
    movie_id: UUID4
    title: str
    plot: str
