from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from aiogram.filters.callback_data import CallbackData

from apps.bot import keyboards, texts
from apps.bot.keyboards import ListCb, StatusCb, UndoRemoveCb
from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.watchlists.core.domain.text_import import Extractor
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.text_import import (
    ImportItemDTO,
    ImportPreviewDTO,
    MatchStatus,
    TitleCandidateDTO,
)
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO

NOW = datetime(2026, 11, 30, tzinfo=UTC)


def _movie(title: str = "Titanic", plot: str = "A ship.") -> MovieDTO:
    return MovieDTO(
        movie_id=uuid4(),
        kind=TitleKind.MOVIE,
        release_year=1997,
        title=title,
        title_ru=None,
        overview_ru=None,
        tmdb_id=None,
        imdb_id=None,
        tmdb_rating=None,
        seasons_count=None,
        origin="American",
        director="James Cameron",
        cast="Leonardo DiCaprio",
        genre="drama",
        wiki_page="https://en.wikipedia.org/wiki/Titanic",
        plot=plot,
    )


def _item(
    status: WatchStatus = WatchStatus.WATCHED,
    score: int | None = 9,
    title: str = "Titanic",
) -> WatchlistItemDTO:
    return WatchlistItemDTO(
        movie_id=uuid4(),
        kind=TitleKind.MOVIE,
        title=title,
        title_ru=None,
        release_year=1997,
        genre="drama",
        status=status,
        added_at=NOW,
        updated_at=NOW,
        my_score=score,
    )


def test_movie_card_escapes_html_and_truncates_plot() -> None:
    movie = _movie(title="Tom & <Jerry>", plot="word " * 200)

    card = texts.movie_card(movie, None)

    assert "Tom &amp; &lt;Jerry&gt;" in card
    plot_line = card.split("\n")[5]
    assert plot_line.endswith("…") and len(plot_line) <= texts.PLOT_LIMIT + 1
    assert "В списке" not in card


def test_movie_card_in_list_shows_status_and_score() -> None:
    card = texts.movie_card(_movie(), _item(WatchStatus.WATCHED, 9))

    assert "В списке:</b> ✅ Посмотрел · ⭐ 9" in card


def test_search_results_numbering_continues_on_next_page() -> None:
    text = texts.search_results([_movie("Alien"), _movie("Heat")], first_number=6)

    assert text == "6. Alien (1997)\n7. Heat (1997)"


def test_watchlist_page_groups_by_status_and_shows_range() -> None:
    page = WatchlistPageDTO(
        items=[
            _item(WatchStatus.WATCHING, None, "Alien"),
            _item(WatchStatus.PLANNED, None, "Heat"),
            _item(WatchStatus.PLANNED, 7, "Up"),
        ],
        total=13,
    )

    text = texts.watchlist_page(page, offset=10, status=None)

    assert text.split("\n") == [
        "<b>Мой список</b>",
        "",
        "<b>▶️ Смотрю</b>",
        "11. Alien (1997)",
        "",
        "<b>📌 Хочу посмотреть</b>",
        "12. Heat (1997)",
        "13. Up (1997) ⭐7",
        "",
        "11–13 из 13",
    ]


@pytest.mark.parametrize(
    ("status", "expected"),
    [(None, texts.EMPTY_LIST), (WatchStatus.PLANNED, texts.EMPTY_FILTERED_LIST)],
)
def test_watchlist_page_empty(status: WatchStatus | None, expected: str) -> None:
    page = WatchlistPageDTO(items=[], total=0)

    assert texts.watchlist_page(page, 0, status) == expected


@pytest.mark.parametrize(
    "data",
    [
        StatusCb(movie_id=uuid4(), status=WatchStatus.WATCHING),
        UndoRemoveCb(movie_id=uuid4(), status=WatchStatus.PLANNED),
        ListCb(status=WatchStatus.WATCHING, page=99),
        ListCb(),
    ],
    ids=lambda d: type(d).__name__,
)
def test_callback_data_roundtrip_fits_telegram_limit(data: CallbackData) -> None:
    packed = data.pack()

    assert len(packed.encode()) <= 64
    assert type(data).unpack(packed) == data


def _callbacks(markup: keyboards.InlineKeyboardMarkup) -> list[str]:
    return [b.callback_data or "" for row in markup.inline_keyboard for b in row]


def test_movie_card_keyboard_not_in_list_offers_planned_watched_and_rating() -> None:
    movie_id = UUID(int=1)

    buttons = [
        b.text
        for row in keyboards.movie_card(movie_id, None).inline_keyboard
        for b in row
    ]

    assert buttons == ["📌 Хочу посмотреть", "✅ Посмотрел", texts.RATE]


def test_movie_card_keyboard_in_list_hides_current_status() -> None:
    markup = keyboards.movie_card(UUID(int=1), _item(WatchStatus.PLANNED))

    texts_on_buttons = [b.text for row in markup.inline_keyboard for b in row]
    assert "📌 Хочу посмотреть" not in texts_on_buttons
    assert texts.REMOVE in texts_on_buttons


def test_watchlist_keyboard_navigation_only_where_pages_exist() -> None:
    items = [_item() for _ in range(10)]
    first = keyboards.watchlist(WatchlistPageDTO(items=items, total=15), None, 0)
    last = keyboards.watchlist(WatchlistPageDTO(items=items[:5], total=15), None, 1)

    assert ListCb(status=None, page=1).pack() in _callbacks(first)
    assert ListCb(status=None, page=0).pack() in _callbacks(last)
    assert ListCb(status=None, page=2).pack() not in _callbacks(last)


@pytest.mark.parametrize(
    ("title_ru", "kind", "expected"),
    [
        (
            "Во все тяжкие",
            TitleKind.SERIES,
            "Во все тяжкие (Breaking Bad, 2008) · сериал",
        ),
        ("breaking bad", TitleKind.MOVIE, "Breaking Bad (2008)"),
        (None, TitleKind.MOVIE, "Breaking Bad (2008)"),
    ],
)
def test_movie_title_russian_first_and_series_mark(
    title_ru: str | None, kind: TitleKind, expected: str
) -> None:
    assert texts.movie_title("Breaking Bad", 2008, title_ru, kind) == expected


def test_series_card_shows_seasons_rating_russian_overview_and_tmdb_link() -> None:
    series = _movie("Breaking Bad", plot="English overview").model_copy(
        update={
            "kind": TitleKind.SERIES,
            "title_ru": "Во все тяжкие",
            "overview_ru": "Учитель химии",
            "tmdb_id": 1396,
            "tmdb_rating": 8.94,
            "seasons_count": 5,
            "wiki_page": None,
        }
    )

    card = texts.movie_card(series, None)

    assert "5 сезонов" in card and "Рейтинг TMDB: 8.9" in card
    assert "Создатели: James Cameron" in card
    assert "Учитель химии" in card and "English overview" not in card
    assert '<a href="https://www.themoviedb.org/tv/1396">TMDB</a>' in card


def test_help_credits_tmdb() -> None:
    assert "themoviedb.org" in texts.HELP


def test_import_summary_of_the_longest_list_fits_a_telegram_message() -> None:
    long_title = "Очень длинное название фильма " * 5
    candidate = TitleCandidateDTO(
        movie_id=uuid4(),
        kind=TitleKind.SERIES,
        title=long_title,
        title_ru=long_title.upper(),
        release_year=2000,
        tmdb_votes=None,
    )
    items = [
        ImportItemDTO(
            query=long_title,
            year=None,
            status=status,
            candidates=[candidate] if status is not MatchStatus.NOT_FOUND else [],
            in_list=in_list,
        )
        for status, in_list in [
            (MatchStatus.MATCHED, False),
            (MatchStatus.MATCHED, True),
            (MatchStatus.AMBIGUOUS, False),
            (MatchStatus.NOT_FOUND, False),
        ]
        for _ in range(50)
    ]
    preview = ImportPreviewDTO(
        items=items, extractor=Extractor.LINES, llm_limit_reached=True
    )

    assert len(texts.import_summary(preview)) <= 4096
