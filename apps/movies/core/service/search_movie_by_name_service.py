from apps.movies.core.domain.title_key import title_key
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.core.ports.requires.title_lookup import TitleLookup


class SearchMovieByNameService:
    """Search by title; a title we do not have is looked up in the external
    catalog (TMDB) and added, so the next search finds it right away."""

    def __init__(
        self,
        movies_query_service: MoviesQueryService,
        # None without a TMDB token: our catalog only.
        title_lookup: TitleLookup | None,
    ) -> None:
        self._movies = movies_query_service
        self._lookup = title_lookup

    def find(self, name: str, limit: int) -> list[MovieDTO]:
        found = self._movies.find_by_name(name=name, limit=limit)
        if self._lookup is None or _has_exact(name, found):
            return found
        if self._lookup.lookup([name]) == 0:
            return found
        return self._movies.find_by_name(name=name, limit=limit)


def _has_exact(name: str, movies: list[MovieDTO]) -> bool:
    key = title_key(name)
    return any(
        key in (title_key(movie.title), title_key(movie.title_ru or ""))
        for movie in movies
    )
