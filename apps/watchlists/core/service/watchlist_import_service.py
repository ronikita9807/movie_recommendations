import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from apps.movies.core.domain.title_key import title_key
from apps.movies.core.ports.requires.title_lookup import TitleLookup
from apps.shared.core.ports.transactions import TransactionManager
from apps.watchlists.core.domain.text_import import Extractor, TextImport
from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry, WatchStatus
from apps.watchlists.core.ports.dto.text_import import (
    ExtractedTitle,
    MatchStatus,
    TitleCandidateDTO,
    TitleChoice,
    TitleExtraction,
    WatchlistImportResultDTO,
)
from apps.watchlists.core.ports.queries.title_match_query_service import (
    TitleMatchQueryService,
)
from apps.watchlists.core.ports.requires.text_imports_repo import (
    TextImportsRepository,
)
from apps.watchlists.core.ports.requires.title_extractor import (
    LlmUnavailableError,
    TitleExtractor,
)
from apps.watchlists.core.ports.requires.title_resolver import TitleResolver
from apps.watchlists.core.ports.requires.watchlist_repo import WatchlistRepository

logger = logging.getLogger(__name__)

# A list longer than this is cut (a 4096-character message rarely has more).
MAX_TITLES = 400
# Catalog titles fetched per query; exact ones are among the most similar.
CANDIDATES_PER_QUERY = 10
# Candidates the LLM chooses from when the match is not certain.
MAX_CHOICES = 3
# Several titles with the same name ("Dune"): the most popular is taken when it
# has this many times more TMDB votes than the next one, otherwise the LLM
# decides.
DOMINANT_VOTES_RATIO = 10
# Sources disagree on the year by one (festival vs release date).
YEAR_TOLERANCE = 1
LLM_LIMIT_WINDOW = timedelta(hours=24)


class WatchlistImportService:
    """Adds a free-form list ("one title per line, with comments") to the
    user's watchlist in one go: no confirmation, the user edits it afterwards.

    At most two LLM requests per import: one extracts the titles, one picks
    the right catalog title for all ambiguous ones at once."""

    def __init__(
        self,
        llm_extractor: TitleExtractor | None,
        line_extractor: TitleExtractor,
        # None without an LLM key: the most popular exact match is taken.
        llm_resolver: TitleResolver | None,
        title_match_query_service: TitleMatchQueryService,
        # None without a TMDB token: our catalog only.
        title_lookup: TitleLookup | None,
        watchlist_repo: WatchlistRepository,
        text_imports_repo: TextImportsRepository,
        transactions: TransactionManager,
        llm_imports_per_day: int,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._llm = llm_extractor
        self._lines = line_extractor
        self._resolver = llm_resolver
        self._matches = title_match_query_service
        self._lookup = title_lookup
        self._watchlist = watchlist_repo
        self._imports = text_imports_repo
        self._transactions = transactions
        self._llm_limit = llm_imports_per_day
        self._clock = clock

    def import_list(
        self, user_id: UUID, text: str, status: WatchStatus
    ) -> WatchlistImportResultDTO:
        limit_reached = self._llm is not None and not self._llm_allowed(user_id)
        use_llm = not limit_reached
        # LLM and TMDB calls take seconds: no transaction is open during them.
        extractor, extraction = self._extract(text, use_llm)
        titles = extraction.titles[:MAX_TITLES]
        matches = [match_title(title, self._candidates(title)) for title in titles]
        self._add_missing_from_catalog(titles, matches)
        resolution = self._resolve(titles, matches, use_llm)

        found: dict[UUID, TitleCandidateDTO] = {}
        not_found: list[str] = []
        for title, movie in zip(titles, resolution.chosen, strict=True):
            if movie is None:
                not_found.append(title.title)
            else:
                found.setdefault(movie.movie_id, movie)  # the same title twice
        added: list[TitleCandidateDTO] = []
        already: list[TitleCandidateDTO] = []
        with self._transactions.transaction():
            for movie in found.values():
                if self._watchlist.get(user_id, movie.movie_id) is not None:
                    already.append(movie)
                    continue
                self._watchlist.add(
                    WatchlistEntry(
                        user_id=user_id, movie_id=movie.movie_id, status=status
                    )
                )
                added.append(movie)
            self._imports.add(
                TextImport(
                    user_id=user_id,
                    extractor=extractor,
                    titles_count=len(extraction.titles),
                    input_tokens=extraction.input_tokens + resolution.input_tokens,
                    output_tokens=extraction.output_tokens + resolution.output_tokens,
                )
            )
        return WatchlistImportResultDTO(
            added=added,
            already_in_list=already,
            not_found=not_found,
            extractor=extractor,
            llm_limit_reached=limit_reached,
        )

    def _llm_allowed(self, user_id: UUID) -> bool:
        since = self._clock() - LLM_LIMIT_WINDOW
        with self._transactions.transaction():
            used = self._imports.count_since(user_id, Extractor.CLAUDE, since)
        return used < self._llm_limit

    def _extract(self, text: str, use_llm: bool) -> tuple[Extractor, TitleExtraction]:
        if self._llm is not None and use_llm:
            try:
                return Extractor.CLAUDE, self._llm.extract(text)
            except LlmUnavailableError:
                logger.warning("LLM title extraction failed", exc_info=True)
        return Extractor.LINES, self._lines.extract(text)

    def _resolve(
        self,
        titles: Sequence[ExtractedTitle],
        matches: list[tuple[MatchStatus, list[TitleCandidateDTO]]],
        use_llm: bool,
    ) -> _Resolution:
        """The chosen catalog title per list title; ambiguous ones are decided
        by one LLM request, or without it by the rule in `fallback_choice`."""
        chosen: list[TitleCandidateDTO | None] = [
            candidates[0] if status is MatchStatus.MATCHED else None
            for status, candidates in matches
        ]
        ambiguous = [
            index
            for index, (status, _) in enumerate(matches)
            if status is MatchStatus.AMBIGUOUS
        ]
        if not ambiguous:
            return _Resolution(chosen)
        choices = [TitleChoice(titles[i], matches[i][1]) for i in ambiguous]
        if self._resolver is not None and use_llm:
            try:
                resolution = self._resolver.resolve(choices)
            except LlmUnavailableError:
                logger.warning("LLM title resolution failed", exc_info=True)
            else:
                for index, choice, movie_id in zip(
                    ambiguous, choices, resolution.chosen, strict=True
                ):
                    chosen[index] = next(
                        (c for c in choice.candidates if c.movie_id == movie_id), None
                    )
                return _Resolution(
                    chosen, resolution.input_tokens, resolution.output_tokens
                )
        for index, choice in zip(ambiguous, choices, strict=True):
            chosen[index] = fallback_choice(choice)
        return _Resolution(chosen)

    def _add_missing_from_catalog(
        self,
        titles: Sequence[ExtractedTitle],
        matches: list[tuple[MatchStatus, list[TitleCandidateDTO]]],
    ) -> None:
        """Titles found only approximately or not at all are looked up in the
        external catalog; if something was added, they are matched again."""
        missing = [
            index
            for index, (status, candidates) in enumerate(matches)
            if status is MatchStatus.NOT_FOUND
            or not any(is_exact(titles[index], c) for c in candidates)
        ]
        if self._lookup is None or not missing:
            return
        queries = [
            query
            for index in missing
            for query in (titles[index].original_title, titles[index].title)
            if query
        ]
        if self._lookup.lookup(queries) == 0:
            return
        for index in missing:
            matches[index] = match_title(titles[index], self._candidates(titles[index]))

    def _candidates(self, title: ExtractedTitle) -> list[TitleCandidateDTO]:
        queries = [title.title]
        if title.original_title and title.original_title != title.title:
            queries.append(title.original_title)
        found: dict[UUID, TitleCandidateDTO] = {}
        for query in queries:
            for candidate in self._matches.find_candidates(query, CANDIDATES_PER_QUERY):
                found.setdefault(candidate.movie_id, candidate)
        return list(found.values())


def match_title(
    title: ExtractedTitle, candidates: Sequence[TitleCandidateDTO]
) -> tuple[MatchStatus, list[TitleCandidateDTO]]:
    """Pick the catalog title for `title`.

    `candidates` come most similar first. Exact matches (by title_key, original
    or Russian title) win; the year and kind narrow them down only when some
    candidates fit, because the extractor can be wrong about them."""
    exact = [c for c in candidates if is_exact(title, c)]
    if title.kind is not None:
        exact = _prefer(exact, lambda c: c.kind is title.kind)
    if title.year is not None:
        year = title.year
        exact = _prefer(exact, lambda c: abs(c.release_year - year) <= YEAR_TOLERANCE)
    if len(exact) == 1:
        return MatchStatus.MATCHED, exact
    if exact:
        by_votes = sorted(exact, key=lambda c: c.tmdb_votes or 0, reverse=True)
        top, second = (c.tmdb_votes or 0 for c in by_votes[:2])
        if top > 0 and top >= DOMINANT_VOTES_RATIO * second:
            return MatchStatus.MATCHED, by_votes[:1]
        return MatchStatus.AMBIGUOUS, by_votes[:MAX_CHOICES]
    if candidates:
        return MatchStatus.AMBIGUOUS, list(candidates[:MAX_CHOICES])
    return MatchStatus.NOT_FOUND, []


def is_exact(title: ExtractedTitle, candidate: TitleCandidateDTO) -> bool:
    """Same title (original or Russian) ignoring case and punctuation."""
    keys = {title_key(t) for t in (title.title, title.original_title) if t} - {""}
    return title_key(candidate.title) in keys or (
        candidate.title_ru is not None and title_key(candidate.title_ru) in keys
    )


def fallback_choice(choice: TitleChoice) -> TitleCandidateDTO | None:
    """Without the LLM: the most popular of the exact matches; titles that are
    only similar are not guessed ("Мажор" is not "Форс-мажор")."""
    exact = [c for c in choice.candidates if is_exact(choice.title, c)]
    return max(exact, key=lambda c: c.tmdb_votes or 0, default=None)


@dataclass(frozen=True)
class _Resolution:
    chosen: list[TitleCandidateDTO | None]
    input_tokens: int = 0
    output_tokens: int = 0


def _prefer(
    candidates: list[TitleCandidateDTO], fits: Callable[[TitleCandidateDTO], bool]
) -> list[TitleCandidateDTO]:
    fitting = [c for c in candidates if fits(c)]
    return fitting or candidates
