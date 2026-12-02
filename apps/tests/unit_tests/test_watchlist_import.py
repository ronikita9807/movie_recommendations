from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from apps.movies.core.domain.movie import TitleKind
from apps.tests.fakes import (
    FakeTitleExtractor,
    FakeTitleLookup,
    FakeTransactionManager,
    InMemoryReviewsRepository,
    InMemoryTextImportsRepository,
    InMemoryWatchlistRepository,
    StaticTitleMatchQueryService,
    candidate,
)
from apps.watchlists.core.domain.text_import import Extractor, TextImport
from apps.watchlists.core.domain.watchlist_entry import WatchlistEntry, WatchStatus
from apps.watchlists.core.ports.dto.text_import import (
    ExtractedTitle,
    MatchStatus,
    TitleCandidateDTO,
    TitleExtraction,
)
from apps.watchlists.core.service.line_title_extractor import (
    LineTitleExtractor,
    parse_line,
)
from apps.watchlists.core.service.watchlist_import_service import (
    WatchlistImportService,
    match_title,
)
from apps.watchlists.core.service.watchlist_service import WatchlistService

USER_ID = uuid4()
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)

TITANIC = candidate("Titanic", 1997, title_ru="Титаник", votes=26000)
TITANIC_1953 = candidate("Titanic", 1953, votes=300)
DUNE_2021 = candidate("Dune", 2021, title_ru="Дюна", votes=12000)
DUNE_1984 = candidate("Dune", 1984, title_ru="Дюна", votes=3000)
BREAKING_BAD = candidate(
    "Breaking Bad", 2008, title_ru="Во все тяжкие", kind=TitleKind.SERIES, votes=15000
)
CATALOG = [TITANIC, TITANIC_1953, DUNE_2021, DUNE_1984, BREAKING_BAD]


# --- line parser -------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "title", "year"),
    [
        ("3. «Титаник» (1997) — 9/10", "Титаник", 1997),
        ("- Breaking Bad | пересмотреть", "Breaking Bad", None),
        ("✅ Дюна, 2021", "Дюна", 2021),
        ("12) Heat [1995] ⭐8", "Heat", 1995),
        ("1917", "1917", None),
        ("(500) Days of Summer", "(500) Days of Summer", None),
        ("Blade Runner 2049 - 8.5/10", "Blade Runner 2049", None),
        ("Mission: Impossible", "Mission: Impossible", None),
    ],
)
def test_parse_line_cleans_marks_scores_comments_and_takes_year(
    line: str, title: str, year: int | None
) -> None:
    assert parse_line(line) == ExtractedTitle(title=title, year=year)


@pytest.mark.parametrize("line", ["", "   ", "Сериалы:", "• ", "9/10"])
def test_parse_line_without_title_returns_none(line: str) -> None:
    assert parse_line(line) is None


def test_line_extractor_one_title_per_line() -> None:
    extraction = LineTitleExtractor().extract("Фильмы:\n1. Heat\n\n2. Up\n")

    assert [t.title for t in extraction.titles] == ["Heat", "Up"]
    assert extraction.input_tokens == extraction.output_tokens == 0


# A real list (user's sample): numbering, stray spaces, any case.
REAL_LIST = "\n".join(
    [
        "1. Папик ",
        "2.  Ведьмак ",
        "3. Стрела ",
        "10. конец гребаного мира ",
        "11. everything sucks ",
        "12. ТЬМА ",
        "26. Мажор ",
        "27. Молодёжка ",
        "28. Во все тяжкие ",
        "29. Выстрел",
    ]
)


def test_line_extractor_real_list_keeps_titles_as_written() -> None:
    extraction = LineTitleExtractor().extract(REAL_LIST)

    assert [t.title for t in extraction.titles] == [
        "Папик",
        "Ведьмак",
        "Стрела",
        "конец гребаного мира",
        "everything sucks",
        "ТЬМА",
        "Мажор",
        "Молодёжка",
        "Во все тяжкие",
        "Выстрел",
    ]


# --- matching ----------------------------------------------------------------


def test_match_single_exact_by_russian_title() -> None:
    status, found = match_title(ExtractedTitle("во все тяжкие"), CATALOG)

    assert (status, found) == (MatchStatus.MATCHED, [BREAKING_BAD])


def test_match_by_original_title_when_written_one_is_unknown() -> None:
    title = ExtractedTitle("Тёмный рыцарь", original_title="Breaking Bad")

    status, found = match_title(title, CATALOG)

    assert (status, found) == (MatchStatus.MATCHED, [BREAKING_BAD])


def test_match_same_title_year_picks_the_right_one() -> None:
    status, found = match_title(ExtractedTitle("Дюна", year=1984), CATALOG)

    assert (status, found) == (MatchStatus.MATCHED, [DUNE_1984])


def test_match_year_off_by_one_still_matches() -> None:
    status, found = match_title(ExtractedTitle("Дюна", year=2020), CATALOG)

    assert found == [DUNE_2021]
    assert status is MatchStatus.MATCHED


def test_match_wrong_year_is_ignored_rather_than_losing_the_title() -> None:
    status, found = match_title(ExtractedTitle("Breaking Bad", year=1990), CATALOG)

    assert (status, found) == (MatchStatus.MATCHED, [BREAKING_BAD])


def test_match_much_more_popular_same_name_is_taken() -> None:
    status, found = match_title(ExtractedTitle("Titanic"), CATALOG)

    assert (status, found) == (MatchStatus.MATCHED, [TITANIC])


def test_match_comparable_same_name_titles_are_ambiguous() -> None:
    status, found = match_title(ExtractedTitle("Dune"), CATALOG)

    assert (status, found) == (MatchStatus.AMBIGUOUS, [DUNE_2021, DUNE_1984])


def test_match_kind_narrows_same_name_titles() -> None:
    series = candidate("Dune", 2000, kind=TitleKind.SERIES, votes=500)
    title = ExtractedTitle("Dune", kind=TitleKind.SERIES)

    status, found = match_title(title, [DUNE_2021, DUNE_1984, series])

    assert (status, found) == (MatchStatus.MATCHED, [series])


def test_match_only_similar_titles_are_offered_as_choices() -> None:
    similar = [candidate(f"Titan {n}", 2000 + n) for n in range(5)]

    status, found = match_title(ExtractedTitle("Titanik"), similar)

    assert (status, found) == (MatchStatus.AMBIGUOUS, similar[:3])


def test_match_no_candidates_not_found() -> None:
    assert match_title(ExtractedTitle("Nothing"), []) == (MatchStatus.NOT_FOUND, [])


# --- service -----------------------------------------------------------------


def _service(
    llm: FakeTitleExtractor | None,
    catalog: list[TitleCandidateDTO] = CATALOG,
    in_watchlist: set[UUID] | None = None,
    limit: int = 5,
    external: dict[str, TitleCandidateDTO] | None = None,
) -> tuple[WatchlistImportService, InMemoryTextImportsRepository]:
    transactions = FakeTransactionManager()
    imports = InMemoryTextImportsRepository(transactions)
    matches = StaticTitleMatchQueryService(list(catalog), in_watchlist)
    service = WatchlistImportService(
        llm_extractor=llm,
        line_extractor=LineTitleExtractor(),
        title_match_query_service=matches,
        title_lookup=(
            FakeTitleLookup(matches, external) if external is not None else None
        ),
        text_imports_repo=imports,
        transactions=transactions,
        llm_imports_per_day=limit,
        clock=lambda: NOW,
    )
    return service, imports


def _llm(*titles: ExtractedTitle) -> FakeTitleExtractor:
    return FakeTitleExtractor(
        TitleExtraction(titles=list(titles), input_tokens=120, output_tokens=40)
    )


def test_preview_with_llm_matches_and_logs_usage() -> None:
    llm = _llm(ExtractedTitle("Титаник", year=1997), ExtractedTitle("Nothing here"))
    service, imports = _service(llm)

    preview = service.preview(USER_ID, "whatever")

    assert preview.extractor is Extractor.CLAUDE
    assert not preview.llm_limit_reached
    assert [(i.query, i.status) for i in preview.items] == [
        ("Титаник", MatchStatus.MATCHED),
        ("Nothing here", MatchStatus.NOT_FOUND),
    ]
    (logged,) = imports.imports
    assert (logged.extractor, logged.titles_count, logged.input_tokens) == (
        Extractor.CLAUDE,
        2,
        120,
    )


def test_preview_marks_titles_already_in_list_and_drops_duplicates() -> None:
    llm = _llm(ExtractedTitle("Titanic"), ExtractedTitle("Титаник"))
    service, _ = _service(llm, in_watchlist={TITANIC.movie_id})

    preview = service.preview(USER_ID, "x")

    (item,) = preview.items
    assert item.in_list


def test_preview_without_llm_parses_lines() -> None:
    service, imports = _service(llm=None)

    preview = service.preview(USER_ID, "1. Во все тяжкие\n2. Дюна (1984)")

    assert preview.extractor is Extractor.LINES
    assert not preview.llm_limit_reached
    assert [i.candidates[0].movie_id for i in preview.items] == [
        BREAKING_BAD.movie_id,
        DUNE_1984.movie_id,
    ]
    assert imports.imports[0].extractor is Extractor.LINES


def test_preview_llm_failure_falls_back_to_lines() -> None:
    llm = FakeTitleExtractor(None)
    service, _ = _service(llm)

    preview = service.preview(USER_ID, "Breaking Bad")

    assert llm.calls == 1
    assert preview.extractor is Extractor.LINES
    assert preview.items[0].status is MatchStatus.MATCHED


def test_preview_llm_daily_limit_reached_uses_lines_without_calling_llm() -> None:
    llm = _llm(ExtractedTitle("Heat"))
    service, imports = _service(llm, limit=2)
    old = NOW - timedelta(hours=25)
    for created_at in (NOW - timedelta(hours=1), NOW - timedelta(hours=23), old):
        imports.imports.append(
            TextImport(
                user_id=USER_ID,
                extractor=Extractor.CLAUDE,
                titles_count=1,
                created_at=created_at,
            )
        )

    preview = service.preview(USER_ID, "Breaking Bad")

    assert llm.calls == 0
    assert preview.llm_limit_reached
    assert preview.extractor is Extractor.LINES


# --- bulk add ----------------------------------------------------------------


def test_add_many_adds_new_and_skips_existing_and_repeated() -> None:
    transactions = FakeTransactionManager()
    watchlist = InMemoryWatchlistRepository(transactions)
    service = WatchlistService(
        watchlist_repo=watchlist,
        reviews_repo=InMemoryReviewsRepository(transactions),
        transactions=transactions,
    )
    existing, new = uuid4(), uuid4()
    watchlist.entries[(USER_ID, existing)] = WatchlistEntry(
        user_id=USER_ID, movie_id=existing, status=WatchStatus.WATCHED
    )

    result = service.add_many(USER_ID, [existing, new, new], WatchStatus.PLANNED)

    assert (result.added, result.skipped) == (1, 1)
    assert watchlist.entries[(USER_ID, existing)].status is WatchStatus.WATCHED
    assert watchlist.entries[(USER_ID, new)].status is WatchStatus.PLANNED


def test_preview_long_list_keeps_up_to_400_titles() -> None:
    titles = [ExtractedTitle(f"Unknown {n}") for n in range(450)]
    service, imports = _service(_llm(*titles), catalog=[])

    preview = service.preview(USER_ID, "x")

    assert len(preview.items) == 400
    assert imports.imports[0].titles_count == 450


# --- titles missing from our catalog ------------------------------------------

MAJOR = candidate("Major", 2014, title_ru="Мажор", kind=TitleKind.SERIES, votes=40)


def test_preview_missing_title_is_added_from_external_catalog_and_matched() -> None:
    llm = _llm(ExtractedTitle("Мажор", original_title="Major"), ExtractedTitle("Heat"))
    service, _ = _service(llm, external={"Major": MAJOR})

    preview = service.preview(USER_ID, "x")

    assert [(i.query, i.status) for i in preview.items] == [
        ("Мажор", MatchStatus.MATCHED),
        ("Heat", MatchStatus.NOT_FOUND),
    ]
    assert preview.items[0].candidates == [MAJOR]


def test_preview_only_similar_titles_are_looked_up_too() -> None:
    similar = candidate("Major League", 1989, votes=900)
    llm = _llm(ExtractedTitle("Major"))
    service, _ = _service(llm, catalog=[similar], external={"Major": MAJOR})

    preview = service.preview(USER_ID, "x")

    assert preview.items[0].status is MatchStatus.MATCHED
    assert preview.items[0].candidates == [MAJOR]


def test_preview_exact_matches_are_not_looked_up() -> None:
    transactions = FakeTransactionManager()
    matches = StaticTitleMatchQueryService(list(CATALOG))
    lookup = FakeTitleLookup(matches, {})
    service = WatchlistImportService(
        llm_extractor=_llm(ExtractedTitle("Во все тяжкие"), ExtractedTitle("Dune")),
        line_extractor=LineTitleExtractor(),
        title_match_query_service=matches,
        title_lookup=lookup,
        text_imports_repo=InMemoryTextImportsRepository(transactions),
        transactions=transactions,
        llm_imports_per_day=5,
    )

    service.preview(USER_ID, "x")

    assert lookup.queries == []
