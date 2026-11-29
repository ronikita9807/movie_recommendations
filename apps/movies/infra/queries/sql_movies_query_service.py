from uuid import UUID

from sqlalchemy import and_, func, or_, select

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.dto.movie import MovieDTO, MovieShortDTO
from apps.movies.core.ports.queries.movies_query_service import MoviesQueryService
from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.movies.infra.persistence.database.movie_vector.movie_vector import (
    MovieVectorRow,
)
from apps.shared.infra.persistence.database.like import LIKE_ESCAPE, contains_pattern
from apps.shared.infra.persistence.database.session import DatabaseSessionManager

# Titles that can get a search vector: they have an English text to embed.
HAS_SEARCH_TEXT = and_(MovieRow.plot.is_not(None), MovieRow.plot != "")


class PostgreSQLMoviesQueryService(MoviesQueryService):
    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def get_movies_by_ids(self, movie_ids: list[UUID]) -> list[MovieDTO]:
        """Return movies in the order of `movie_ids` (e.g. by relevance)."""
        stmt = select(MovieRow).where(MovieRow.movie_id.in_(movie_ids))
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            by_id = {row.movie_id: self._deserialize_movie(row) for row in rows}
        return [by_id[movie_id] for movie_id in movie_ids if movie_id in by_id]

    def get_movies_without_vectors(self) -> list[MovieShortDTO]:
        stmt = (
            select(MovieRow.movie_id, MovieRow.title, MovieRow.plot)
            .outerjoin(MovieVectorRow, MovieVectorRow.movie_id == MovieRow.movie_id)
            .where(MovieVectorRow.movie_id.is_(None), HAS_SEARCH_TEXT)
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).all()
            return [
                # plot is not NULL here: filtered by HAS_SEARCH_TEXT
                MovieShortDTO(movie_id=row.movie_id, title=row.title, plot=row.plot)
                for row in rows
            ]

    def find_by_name(self, name: str, limit: int) -> list[MovieDTO]:
        # Original (English) or Russian title. ILIKE on the columns themselves
        # (not lower(...)) so that the trigram indexes are used.
        pattern = contains_pattern(name)
        title = func.lower(MovieRow.title)
        title_ru = func.lower(func.coalesce(MovieRow.title_ru, ""))
        query = name.lower()
        stmt = (
            select(MovieRow)
            .where(
                or_(
                    MovieRow.title.ilike(pattern, escape=LIKE_ESCAPE),
                    MovieRow.title_ru.ilike(pattern, escape=LIKE_ESCAPE),
                )
            )
            .order_by(
                or_(title == query, title_ru == query).desc(),
                or_(
                    func.starts_with(title, query), func.starts_with(title_ru, query)
                ).desc(),
                # Popular first among equally good matches (CSV-only: last).
                MovieRow.tmdb_votes.desc().nulls_last(),
                MovieRow.title,
                MovieRow.release_year,
            )
            .limit(limit)
        )
        with self._db.transaction():
            rows = self._db.session.execute(stmt).scalars().all()
            return [self._deserialize_movie(row) for row in rows]

    @staticmethod
    def _deserialize_movie(movie_row: MovieRow) -> MovieDTO:
        return MovieDTO(
            movie_id=movie_row.movie_id,
            kind=TitleKind(movie_row.kind),
            release_year=movie_row.release_year,
            title=movie_row.title,
            title_ru=movie_row.title_ru,
            origin=movie_row.origin,
            director=movie_row.director,
            cast=movie_row.cast,
            genre=movie_row.genre,
            wiki_page=movie_row.wiki_page,
            plot=movie_row.plot,
            overview_ru=movie_row.overview_ru,
            tmdb_id=movie_row.tmdb_id,
            imdb_id=movie_row.imdb_id,
            tmdb_rating=movie_row.tmdb_rating,
            seasons_count=movie_row.seasons_count,
        )
