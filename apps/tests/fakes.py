"""In-memory fakes implementing the ports, for service tests without a DB."""

from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID, uuid4

from apps.movies.core.domain.movie import Movie, TitleKind
from apps.movies.core.domain.movie_vector import MovieVector
from apps.movies.core.ports.dto.catalog_title import CatalogTitle
from apps.movies.core.ports.dto.movie import MovieDTO, MovieShortDTO
from apps.movies.core.ports.requires.catalog_source import CatalogSourceUnavailableError
from apps.reviews.core.domain.review import Review
from apps.shared.core.exceptions import (
    ConflictError,
    NotFoundError,
    ObjectExistsException,
)
from apps.users.core.domain.telegram_account import TelegramAccount
from apps.users.core.domain.user import User
from apps.watchlists.core.domain.text_import import Extractor, TextImport
from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry
from apps.watchlists.core.ports.dto.text_import import (
    TitleCandidateDTO,
    TitleChoice,
    TitleExtraction,
    TitleResolution,
)
from apps.watchlists.core.ports.requires.title_extractor import (
    LlmUnavailableError,
)


class FakeTransactionManager:
    def __init__(self) -> None:
        self.started = 0
        self.committed = 0
        self.active = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.started += 1
        self.active = True
        try:
            yield
            self.committed += 1
        finally:
            self.active = False


class KeywordVectorizer:
    """Deterministic stand-in for the embedding model: one dimension per keyword.

    A constant component keeps every vector non-zero (cosine distance to a zero
    vector is undefined).
    """

    def __init__(self, keywords: list[str], dimensions: int) -> None:
        self._keywords = keywords
        self._dimensions = dimensions

    def embed_query(self, text: str) -> list[float]:
        return self._vectorize(text)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vectorize(text) for text in texts]

    def _vectorize(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        words = text.lower().split()
        for index, keyword in enumerate(self._keywords):
            vector[index] = float(words.count(keyword))
        vector[-1] = 0.1
        return vector


class FakeMoviesSource:
    def __init__(self, movies: list[dict[str, str | int]]) -> None:
        self._movies = movies

    def get_movies_data(self) -> list[Movie]:
        # New domain objects (and ids) on every call, like reading the CSV again.
        return [Movie.model_validate(movie) for movie in self._movies]


class InMemoryMoviesRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.movies: dict[UUID, Movie] = {}
        self.locked = False

    def lock_catalog(self) -> None:
        assert self._transactions.active, "lock_catalog() needs a transaction"
        self.locked = True

    def has_any(self) -> bool:
        return bool(self.movies)

    def save(self, movies: list[Movie]) -> None:
        assert self._transactions.active, "save() must run inside a transaction"
        self.movies.update({movie.movie_id: movie for movie in movies})

    def update(self, movies: list[Movie]) -> None:
        assert self._transactions.active, "update() must run inside a transaction"
        for movie in movies:
            assert movie.movie_id in self.movies, "update() of an unknown movie"
            self.movies[movie.movie_id] = movie

    def get_many(self, movie_ids: list[UUID]) -> list[Movie]:
        return [self.movies[i].model_copy() for i in movie_ids if i in self.movies]

    def get_by_tmdb_ids(self, kind: TitleKind, tmdb_ids: list[int]) -> list[Movie]:
        return [
            movie.model_copy()
            for movie in self.movies.values()
            if movie.kind is kind and movie.tmdb_id in tmdb_ids
        ]

    def existing_tmdb_ids(self, kind: TitleKind, tmdb_ids: list[int]) -> set[int]:
        return {m.tmdb_id for m in self.get_by_tmdb_ids(kind, tmdb_ids) if m.tmdb_id}

    def least_recently_synced(self, limit: int) -> list[tuple[TitleKind, int]]:
        synced = sorted(
            (m for m in self.movies.values() if m.tmdb_id is not None),
            key=lambda m: (m.tmdb_synced_at is not None, m.tmdb_synced_at, m.tmdb_id),
        )
        return [(m.kind, m.tmdb_id) for m in synced if m.tmdb_id is not None][:limit]

    def unlinked_title_keys(self) -> list[tuple[UUID, str, int]]:
        return [
            (movie.movie_id, movie.title, movie.release_year)
            for movie in self.movies.values()
            if movie.kind is TitleKind.MOVIE and movie.tmdb_id is None
        ]

    def delete(self) -> None:
        self.movies.clear()


class InMemoryMovieVectorsRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.saved_batches: list[list[MovieVector]] = []
        self.deleted: list[UUID] = []

    def save(self, movie_vectors: list[MovieVector]) -> None:
        assert self._transactions.active, "save() must run inside a transaction"
        self.saved_batches.append(list(movie_vectors))

    def delete(self) -> None:
        self.saved_batches.clear()

    def delete_many(self, movie_ids: list[UUID]) -> None:
        assert self._transactions.active, "delete_many() must run in a transaction"
        self.deleted.extend(movie_ids)


class StaticMoviesQueryService:
    def __init__(self, without_vectors: list[MovieShortDTO]) -> None:
        self._without_vectors = without_vectors

    def get_movies_by_ids(self, movie_ids: list[UUID]) -> list[MovieDTO]:
        return []

    def get_movies_without_vectors(self) -> list[MovieShortDTO]:
        return self._without_vectors

    def find_by_name(self, name: str, limit: int) -> list[MovieDTO]:
        return []


class InMemoryReviewsRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.reviews: dict[tuple[UUID, UUID], Review] = {}

    def get(self, user_id: UUID, movie_id: UUID) -> Review | None:
        review = self.reviews.get((user_id, movie_id))
        return review.model_copy() if review else None

    def add(self, review: Review) -> None:
        assert self._transactions.active, "add() must run inside a transaction"
        self.reviews[(review.user_id, review.movie_id)] = review

    def update(self, review: Review) -> None:
        assert self._transactions.active, "update() must run inside a transaction"
        key = (review.user_id, review.movie_id)
        if key not in self.reviews:
            raise NotFoundError("Review not found")
        self.reviews[key] = review

    def delete_one(self, user_id: UUID, movie_id: UUID) -> bool:
        return self.reviews.pop((user_id, movie_id), None) is not None

    def delete(self) -> None:
        self.reviews.clear()


class InMemoryUsersRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.users: dict[UUID, User] = {}
        # Simulates ON DELETE CASCADE from users to Telegram accounts.
        self.on_delete: list[InMemoryTelegramAccountsRepository] = []

    def save(self, user: User) -> None:
        assert self._transactions.active, "save() must run inside a transaction"
        if self.user_name_taken(user.user_name):
            raise ObjectExistsException("User already exists in database")
        self.users[user.user_id] = user

    def get(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def user_name_taken(self, user_name: str) -> bool:
        return any(user.user_name == user_name for user in self.users.values())

    def delete_one(self, user_id: UUID) -> bool:
        assert self._transactions.active, "delete_one() must run inside a transaction"
        for accounts in self.on_delete:
            accounts.accounts = {
                key: account
                for key, account in accounts.accounts.items()
                if account.user_id != user_id
            }
        return self.users.pop(user_id, None) is not None

    def delete(self) -> None:
        self.users.clear()


class InMemoryTelegramAccountsRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.accounts: dict[UUID, TelegramAccount] = {}

    def add(self, account: TelegramAccount) -> None:
        assert self._transactions.active, "add() must run inside a transaction"
        if any(
            other.telegram_username == account.telegram_username
            for other in self.accounts.values()
        ):
            raise ObjectExistsException("This Telegram username is already invited")
        self.accounts[account.id] = account

    def get(self, account_id: UUID) -> TelegramAccount | None:
        return self.accounts.get(account_id)

    def get_by_telegram_id(self, telegram_id: int) -> TelegramAccount | None:
        return next(
            (a for a in self.accounts.values() if a.telegram_id == telegram_id), None
        )

    def get_invite_for_update(self, telegram_username: str) -> TelegramAccount | None:
        assert self._transactions.active, "locking needs a transaction"
        return next(
            (
                a
                for a in self.accounts.values()
                if a.telegram_username == telegram_username and not a.is_linked
            ),
            None,
        )

    def update(self, account: TelegramAccount) -> None:
        assert self._transactions.active, "update() must run inside a transaction"
        if account.id not in self.accounts:
            raise ConflictError("Telegram account was deleted")
        self.accounts[account.id] = account

    def delete_one(self, account_id: UUID) -> bool:
        assert self._transactions.active, "delete_one() must run inside a transaction"
        return self.accounts.pop(account_id, None) is not None


class InMemoryWatchlistRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.entries: dict[tuple[UUID, UUID], WatchlistEntry] = {}

    def get(self, user_id: UUID, movie_id: UUID) -> WatchlistEntry | None:
        entry = self.entries.get((user_id, movie_id))
        return entry.model_copy() if entry else None

    def add(self, entry: WatchlistEntry) -> None:
        assert self._transactions.active, "add() must run inside a transaction"
        key = (entry.user_id, entry.movie_id)
        if key in self.entries:
            raise ConflictError("Movie is already in the watchlist")
        self.entries[key] = entry

    def update(self, entry: WatchlistEntry) -> None:
        assert self._transactions.active, "update() must run inside a transaction"
        key = (entry.user_id, entry.movie_id)
        if key not in self.entries:
            raise NotFoundError("Movie is not in the watchlist")
        self.entries[key] = entry

    def delete_one(self, user_id: UUID, movie_id: UUID) -> bool:
        assert self._transactions.active, "delete_one() must run inside a transaction"
        return self.entries.pop((user_id, movie_id), None) is not None


def catalog_title(
    tmdb_id: int,
    title: str,
    year: int = 2000,
    kind: TitleKind = TitleKind.MOVIE,
    **overrides: object,
) -> CatalogTitle:
    """A TMDB title with plausible defaults; `overrides` replace any field."""
    fields: dict[str, object] = {
        "kind": kind,
        "tmdb_id": tmdb_id,
        "title": title,
        "original_title": title,
        "release_year": year,
        "overview": f"{title} overview",
        "title_ru": None,
        "overview_ru": None,
        "genres": ["Drama"],
        "directors": ["Someone"],
        "cast": ["Actor"],
        "imdb_id": None,
        "rating": 7.5,
        "votes": 1000,
        "seasons_count": 3 if kind is TitleKind.SERIES else None,
    }
    return CatalogTitle.model_validate({**fields, **overrides})


class FakeCatalogSource:
    """CatalogSource over a fixed list of titles; the list order is popularity."""

    def __init__(self, titles: list[CatalogTitle]) -> None:
        self.titles = titles
        self.searched: list[str] = []
        self.available = True

    def popular_ids(self, kind: TitleKind, limit: int) -> list[int]:
        return [t.tmdb_id for t in self.titles if t.kind is kind][:limit]

    def fetch_titles(
        self, kind: TitleKind, tmdb_ids: Sequence[int]
    ) -> Iterator[CatalogTitle]:
        wanted = set(tmdb_ids)
        return iter(t for t in self.titles if t.kind is kind and t.tmdb_id in wanted)

    def search(
        self, queries: Sequence[str], per_query: int
    ) -> list[tuple[TitleKind, int]]:
        """Substring of the title, original or Russian title, ignoring case."""
        if not self.available:
            raise CatalogSourceUnavailableError("TMDB is down")
        self.searched.extend(queries)
        found: list[tuple[TitleKind, int]] = []
        for query in queries:
            q = query.casefold()
            matches = [
                (t.kind, t.tmdb_id)
                for t in self.titles
                if any(
                    q in (name or "").casefold()
                    for name in (t.title, t.original_title, t.title_ru)
                )
            ]
            found.extend(matches[:per_query])
        return list(dict.fromkeys(found))


class InMemoryTextImportsRepository:
    def __init__(self, transactions: FakeTransactionManager) -> None:
        self._transactions = transactions
        self.imports: list[TextImport] = []

    def add(self, text_import: TextImport) -> None:
        assert self._transactions.active, "add() must run inside a transaction"
        self.imports.append(text_import)

    def count_since(self, user_id: UUID, extractor: Extractor, since: datetime) -> int:
        assert self._transactions.active, "count_since() needs a transaction"
        return sum(
            1
            for i in self.imports
            if i.user_id == user_id
            and i.extractor is extractor
            and i.created_at >= since
        )


class StaticTitleMatchQueryService:
    """Candidates by a case-insensitive substring of the title (no trigrams)."""

    def __init__(
        self,
        candidates: Sequence[TitleCandidateDTO],
        in_watchlist: set[UUID] | None = None,
    ) -> None:
        self.candidates = list(candidates)
        self.in_watchlist = in_watchlist or set()

    def find_candidates(self, title: str, limit: int) -> list[TitleCandidateDTO]:
        query = title.casefold()
        return [
            c
            for c in self.candidates
            if query in c.title.casefold() or query in (c.title_ru or "").casefold()
        ][:limit]

    def movie_ids_in_watchlist(
        self, user_id: UUID, movie_ids: Collection[UUID]
    ) -> set[UUID]:
        return self.in_watchlist & set(movie_ids)


class FakeTitleExtractor:
    """Returns the given titles, or fails like an unavailable LLM."""

    def __init__(self, extraction: TitleExtraction | None) -> None:
        self.extraction = extraction
        self.calls = 0

    def extract(self, text: str) -> TitleExtraction:
        self.calls += 1
        if self.extraction is None:
            raise LlmUnavailableError("LLM is down")
        return self.extraction


def candidate(
    title: str,
    year: int,
    title_ru: str | None = None,
    kind: TitleKind = TitleKind.MOVIE,
    votes: int | None = None,
) -> TitleCandidateDTO:
    return TitleCandidateDTO(
        movie_id=uuid4(),
        kind=kind,
        title=title,
        title_ru=title_ru,
        release_year=year,
        tmdb_votes=votes,
    )


class FakeTitleLookup:
    """Adds prepared candidates to a StaticTitleMatchQueryService when a query
    matches one of them (like a TMDB search that imports titles)."""

    def __init__(
        self,
        catalog: StaticTitleMatchQueryService,
        external: dict[str, TitleCandidateDTO],
    ) -> None:
        self._catalog = catalog
        self._external = external
        self.queries: list[str] = []

    def lookup(self, queries: Sequence[str]) -> int:
        self.queries.extend(queries)
        found = [self._external.pop(q) for q in queries if q in self._external]
        self._catalog.candidates.extend(found)
        return len(found)


class FakeTitleResolver:
    """Picks the candidate with the given movie_id per title as written
    (missing title -> None), or fails like an unavailable LLM."""

    def __init__(self, picks: dict[str, UUID] | None) -> None:
        self.picks = picks
        self.calls: list[list[str]] = []

    def resolve(self, choices: Sequence[TitleChoice]) -> TitleResolution:
        self.calls.append([choice.title.title for choice in choices])
        if self.picks is None:
            raise LlmUnavailableError("LLM is down")
        return TitleResolution(
            chosen=[self.picks.get(choice.title.title) for choice in choices],
            input_tokens=50,
            output_tokens=10,
        )
