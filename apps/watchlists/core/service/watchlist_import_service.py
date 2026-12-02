import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from apps.movies.core.domain.title_key import title_key
from apps.movies.core.ports.requires.title_lookup import TitleLookup
from apps.shared.core.ports.transactions import TransactionManager
from apps.watchlists.core.domain.text_import import Extractor, TextImport
from apps.watchlists.core.ports.dto.text_import import (
    ExtractedTitle,
    ImportItemDTO,
    ImportPreviewDTO,
    MatchStatus,
    TitleCandidateDTO,
    TitleExtraction,
)
from apps.watchlists.core.ports.queries.title_match_query_service import (
    TitleMatchQueryService,
)
from apps.watchlists.core.ports.requires.text_imports_repo import (
    TextImportsRepository,
)
from apps.watchlists.core.ports.requires.title_extractor import (
    TitleExtractor,
    TitleExtractorUnavailableError,
)

logger = logging.getLogger(__name__)

# A list longer than this is cut (a 4096-character message rarely has more).
MAX_TITLES = 400
# Catalog titles fetched per query; exact ones are among the most similar.
CANDIDATES_PER_QUERY = 10
# Shown to the user to choose from when the match is not certain.
MAX_CHOICES = 3
# Several titles with the same name ("Dune"): the most popular is taken when it
# has this many times more TMDB votes than the next one, otherwise ask.
DOMINANT_VOTES_RATIO = 10
# Sources disagree on the year by one (festival vs release date).
YEAR_TOLERANCE = 1
LLM_LIMIT_WINDOW = timedelta(hours=24)


class WatchlistImportService:
    """Turns a free-form list ("one title per line, with comments") into
    catalog titles. Nothing is added here: the user confirms the result first
    (WatchlistService.add_many)."""

    def __init__(
        self,
        llm_extractor: TitleExtractor | None,
        line_extractor: TitleExtractor,
        title_match_query_service: TitleMatchQueryService,
        # None without a TMDB token: our catalog only.
        title_lookup: TitleLookup | None,
        text_imports_repo: TextImportsRepository,
        transactions: TransactionManager,
        llm_imports_per_day: int,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._llm = llm_extractor
        self._lines = line_extractor
        self._matches = title_match_query_service
        self._lookup = title_lookup
        self._imports = text_imports_repo
        self._transactions = transactions
        self._llm_limit = llm_imports_per_day
        self._clock = clock

    def preview(self, user_id: UUID, text: str) -> ImportPreviewDTO:
        limit_reached = self._llm is not None and not self._llm_allowed(user_id)
        # The LLM call takes seconds: no transaction is open during it.
        extractor, extraction = self._extract(text, use_llm=not limit_reached)
        items = self._match_all(user_id, extraction.titles[:MAX_TITLES])
        with self._transactions.transaction():
            self._imports.add(
                TextImport(
                    user_id=user_id,
                    extractor=extractor,
                    titles_count=len(extraction.titles),
                    input_tokens=extraction.input_tokens,
                    output_tokens=extraction.output_tokens,
                )
            )
        return ImportPreviewDTO(
            items=items, extractor=extractor, llm_limit_reached=limit_reached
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
            except TitleExtractorUnavailableError:
                logger.warning("LLM title extraction failed", exc_info=True)
        return Extractor.LINES, self._lines.extract(text)

    def _match_all(
        self, user_id: UUID, titles: Sequence[ExtractedTitle]
    ) -> list[ImportItemDTO]:
        matches = [match_title(title, self._candidates(title)) for title in titles]
        self._add_missing_from_catalog(titles, matches)
        resolved: list[tuple[ExtractedTitle, MatchStatus, list[TitleCandidateDTO]]] = []
        seen: set[UUID] = set()
        for title, (status, candidates) in zip(titles, matches, strict=True):
            if status is MatchStatus.MATCHED:
                if candidates[0].movie_id in seen:
                    continue  # the same title twice in the list
                seen.add(candidates[0].movie_id)
            resolved.append((title, status, candidates))
        in_list = self._matches.movie_ids_in_watchlist(user_id, seen) if seen else set()
        return [
            ImportItemDTO(
                query=title.title,
                year=title.year,
                status=status,
                candidates=candidates,
                in_list=(
                    status is MatchStatus.MATCHED and candidates[0].movie_id in in_list
                ),
            )
            for title, status, candidates in resolved
        ]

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


def _prefer(
    candidates: list[TitleCandidateDTO], fits: Callable[[TitleCandidateDTO], bool]
) -> list[TitleCandidateDTO]:
    fitting = [c for c in candidates if fits(c)]
    return fitting or candidates
