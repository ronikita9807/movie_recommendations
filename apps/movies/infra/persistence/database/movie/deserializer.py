from apps.movies.core.domain.movie import Movie, TitleKind
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.movies.infra.persistence.database.movie.serializer import COPIED_FIELDS


def deserialize_movie(row: MovieRow) -> Movie:
    return Movie.model_validate(
        {
            "movie_id": row.movie_id,
            "kind": TitleKind(row.kind),
            **{field: getattr(row, field) for field in COPIED_FIELDS},
        }
    )
