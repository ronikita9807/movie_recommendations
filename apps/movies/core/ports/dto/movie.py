from pydantic import UUID4, ConfigDict

from apps.shared.core.domain.base import BaseDTOModel


class MovieDTO(BaseDTOModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "movieId": "8a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
                    "releaseYear": 1997,
                    "title": "Titanic",
                    "origin": "American",
                    "director": "James Cameron",
                    "cast": "Leonardo DiCaprio, Kate Winslet",
                    "genre": "drama",
                    "wikiPage": "https://en.wikipedia.org/wiki/Titanic_(1997_film)",
                    "plot": "A love story aboard the ill-fated RMS Titanic...",
                }
            ]
        }
    )

    movie_id: UUID4
    release_year: int
    title: str
    origin: str
    director: str
    cast: str
    genre: str
    wiki_page: str
    plot: str


class MovieShortDTO(BaseDTOModel):
    movie_id: UUID4
    title: str
    plot: str
