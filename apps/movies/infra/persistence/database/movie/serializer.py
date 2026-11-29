from apps.movies.core.domain.movie import Movie
from apps.movies.infra.persistence.database.movie.movie import MovieRow

# Fields copied as is between the domain model and the row (all but the ids
# and the enum).
COPIED_FIELDS = (
    "release_year",
    "title",
    "origin",
    "director",
    "cast",
    "genre",
    "wiki_page",
    "plot",
    "tmdb_id",
    "imdb_id",
    "title_ru",
    "overview_ru",
    "tmdb_rating",
    "tmdb_votes",
    "seasons_count",
    "tmdb_synced_at",
)


def serialize_movie(movie: Movie) -> MovieRow:
    row = MovieRow(movie_id=movie.movie_id, kind=movie.kind.value)
    copy_movie_fields(movie, row)
    return row


def copy_movie_fields(movie: Movie, row: MovieRow) -> None:
    row.kind = movie.kind.value
    for field in COPIED_FIELDS:
        setattr(row, field, getattr(movie, field))
