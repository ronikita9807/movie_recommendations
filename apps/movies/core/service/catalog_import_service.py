from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched
from uuid import UUID

from apps.movies.core.domain.movie import Movie, TitleKind
from apps.movies.core.domain.title_key import title_key
from apps.movies.core.ports.dto.catalog_title import CatalogTitle
from apps.movies.core.ports.requires.catalog_source import CatalogSource
from apps.movies.core.ports.requires.movie_vectors_repo import MovieVectorsRepository
from apps.movies.core.ports.requires.movies_repo import MoviesRepository
from apps.shared.core.ports.transactions import TransactionManager

# Titles written per transaction: network calls happen between transactions,
# a transaction only writes an already fetched batch.
BATCH_SIZE = 200
CAST_LIMIT = 5


@dataclass
class ImportStats:
    created: int = 0
    # Already imported from TMDB earlier: refreshed
    updated: int = 0
    # CSV movies linked to their TMDB entry (same title and year, unambiguous)
    linked: int = 0
    # Refreshed titles whose search text changed: their vectors are dropped and
    # computed again by the next vectorization run
    revectorize: int = 0

    @property
    def total(self) -> int:
        return self.created + self.updated + self.linked


def _title_key(title: str, year: int) -> tuple[str, int]:
    """See title_key; the year must match exactly."""
    return title_key(title), year


class CatalogImportService:
    """Imports popular movies and series from the external catalog (TMDB).

    Re-running is safe: titles are matched by TMDB id and refreshed. A movie
    from the CSV dataset with the same title and year (and no other candidate)
    is linked instead of duplicated; it keeps its Wikipedia plot, which gives
    better description search than the short TMDB overview.
    """

    def __init__(
        self,
        catalog_source: CatalogSource,
        movies_repo: MoviesRepository,
        movie_vectors_repo: MovieVectorsRepository,
        transactions: TransactionManager,
    ) -> None:
        self._source = catalog_source
        self._movies = movies_repo
        self._vectors = movie_vectors_repo
        self._transactions = transactions

    def import_popular(
        self,
        kind: TitleKind,
        limit: int,
        on_batch: Callable[[ImportStats], None] | None = None,
    ) -> ImportStats:
        return self.import_titles(kind, self._source.popular_ids(kind, limit), on_batch)

    def import_titles(
        self,
        kind: TitleKind,
        tmdb_ids: Sequence[int],
        on_batch: Callable[[ImportStats], None] | None = None,
    ) -> ImportStats:
        """Fetch these titles from the catalog and add or refresh them."""
        csv_candidates = self._csv_candidates() if kind is TitleKind.MOVIE else {}
        stats = ImportStats()
        titles: Iterable[CatalogTitle] = self._source.fetch_titles(kind, tmdb_ids)
        for batch in batched(titles, BATCH_SIZE, strict=False):
            with self._transactions.transaction():
                self._upsert(kind, list(batch), csv_candidates, stats)
            if on_batch is not None:
                on_batch(stats)
        return stats

    def _csv_candidates(self) -> dict[tuple[str, int], list[UUID]]:
        with self._transactions.transaction():
            keys = self._movies.unlinked_title_keys()
        candidates: dict[tuple[str, int], list[UUID]] = defaultdict(list)
        for movie_id, title, year in keys:
            candidates[_title_key(title, year)].append(movie_id)
        return candidates

    def _upsert(
        self,
        kind: TitleKind,
        titles: list[CatalogTitle],
        csv_candidates: dict[tuple[str, int], list[UUID]],
        stats: ImportStats,
    ) -> None:
        now = datetime.now(UTC)
        known = {
            movie.tmdb_id: movie
            for movie in self._movies.get_by_tmdb_ids(
                kind, [title.tmdb_id for title in titles]
            )
        }
        to_link: dict[UUID, CatalogTitle] = {}
        to_create: list[Movie] = []
        to_update: list[Movie] = []
        stale_vectors: list[UUID] = []
        for title in titles:
            existing = known.get(title.tmdb_id)
            if existing is not None:
                refreshed = _refreshed(existing, title, now)
                to_update.append(refreshed)
                stats.updated += 1
                if refreshed.plot != existing.plot:
                    stale_vectors.append(existing.movie_id)
                continue
            csv_id = self._unique_csv_match(title, csv_candidates)
            if csv_id is not None:
                to_link[csv_id] = title
                continue
            to_create.append(_new_title(title, now))
            stats.created += 1

        for movie in self._movies.get_many(list(to_link)):
            to_update.append(_refreshed(movie, to_link[movie.movie_id], now))
            stats.linked += 1
        if to_update:
            self._movies.update(to_update)
        if to_create:
            self._movies.save(to_create)
        if stale_vectors:
            self._vectors.delete_many(stale_vectors)
            stats.revectorize += len(stale_vectors)

    @staticmethod
    def _unique_csv_match(
        title: CatalogTitle, csv_candidates: dict[tuple[str, int], list[UUID]]
    ) -> UUID | None:
        if title.kind is not TitleKind.MOVIE:
            return None
        for name in dict.fromkeys((title.title, title.original_title)):
            ids = csv_candidates.get(_title_key(name, title.release_year), [])
            if len(ids) == 1:
                # Consumed: the same CSV movie must not be linked twice.
                return csv_candidates.pop(_title_key(name, title.release_year))[0]
            if len(ids) > 1:
                return None  # ambiguous (remakes, same-name films): do not guess
        return None


def _join(values: list[str], limit: int | None = None) -> str | None:
    return ", ".join(values[:limit]) or None


def _new_title(title: CatalogTitle, now: datetime) -> Movie:
    return Movie(
        kind=title.kind,
        release_year=title.release_year,
        title=title.title,
        director=_join(title.directors),
        cast=_join(title.cast, CAST_LIMIT),
        genre=_join(title.genres),
        plot=title.overview,
    ).model_copy(update=_tmdb_fields(title, now))


def _refreshed(movie: Movie, title: CatalogTitle, now: datetime) -> Movie:
    """`movie` with fresh TMDB fields. Fields that came from the CSV (title,
    Wikipedia plot, director...) are kept; missing ones are filled in."""
    is_csv_movie = movie.wiki_page is not None
    return movie.model_copy(
        update={
            "title": movie.title if is_csv_movie else title.title,
            "plot": movie.plot if is_csv_movie else title.overview,
            "director": movie.director or _join(title.directors),
            "cast": movie.cast or _join(title.cast, CAST_LIMIT),
            "genre": movie.genre or _join(title.genres),
            **_tmdb_fields(title, now),
        }
    )


# object: model_copy(update=...) takes a field -> value mapping of mixed types.
def _tmdb_fields(title: CatalogTitle, now: datetime) -> dict[str, object]:
    return {
        "tmdb_id": title.tmdb_id,
        "imdb_id": title.imdb_id,
        "title_ru": title.title_ru,
        "overview_ru": title.overview_ru,
        "tmdb_rating": title.rating,
        "tmdb_votes": title.votes,
        "seasons_count": title.seasons_count,
        "tmdb_synced_at": now,
    }
