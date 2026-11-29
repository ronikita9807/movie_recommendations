"""Keyboards and callback data of the bot."""

from collections.abc import Sequence
from uuid import UUID

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from apps.bot import texts
from apps.bot.texts import SearchMode
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO

# Telegram limits callback data to 64 bytes: short prefixes, UUIDs are 36 chars.


class ModeCb(CallbackData, prefix="sm"):
    """Search mode chosen for a query typed before any mode was selected."""

    mode: SearchMode


class MoreCb(CallbackData, prefix="mr"):
    """Next 5 results of the last search."""

    page: int


class OpenMovieCb(CallbackData, prefix="m"):
    """Open the movie card as a new message."""

    movie_id: UUID


class RefreshMovieCb(CallbackData, prefix="mc"):
    """Redraw the card in place (e.g. after cancelling the rating)."""

    movie_id: UUID


class StatusCb(CallbackData, prefix="s"):
    movie_id: UUID
    status: WatchStatus


class AskRatingCb(CallbackData, prefix="ra"):
    movie_id: UUID


class RateCb(CallbackData, prefix="r"):
    movie_id: UUID
    score: int


class RemoveCb(CallbackData, prefix="rm"):
    movie_id: UUID


class UndoRemoveCb(CallbackData, prefix="u"):
    """Put the movie back with the status it had."""

    movie_id: UUID
    status: WatchStatus


class ListCb(CallbackData, prefix="l"):
    """A page of the user's list; `status` None means all statuses."""

    status: WatchStatus | None = None
    page: int = 0


LIST_PAGE_SIZE = 10
SEARCH_PAGE_SIZE = 5


def _button(text: str, data: CallbackData) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data.pack())


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=texts.BUTTON_BY_NAME),
                KeyboardButton(text=texts.BUTTON_BY_DESCRIPTION),
            ],
            [KeyboardButton(text=texts.BUTTON_MY_LIST)],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def mode_choice() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _button(label, ModeCb(mode=mode))
                for mode, label in texts.MODE_BUTTONS.items()
            ]
        ]
    )


def search_results(
    movies: Sequence[MovieDTO], first_number: int, next_page: int | None
) -> InlineKeyboardMarkup:
    numbers = [
        _button(str(number), OpenMovieCb(movie_id=movie.movie_id))
        for number, movie in enumerate(movies, start=first_number)
    ]
    rows = [numbers]
    if next_page is not None:
        rows.append([_button(texts.MORE_RESULTS, MoreCb(page=next_page))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def movie_card(movie_id: UUID, item: WatchlistItemDTO | None) -> InlineKeyboardMarkup:
    if item is None:
        status_row = [
            _button(
                texts.STATUS_LABELS[status], StatusCb(movie_id=movie_id, status=status)
            )
            for status in (WatchStatus.PLANNED, WatchStatus.WATCHED)
        ]
        rows = [status_row, [_button(texts.RATE, AskRatingCb(movie_id=movie_id))]]
    else:
        status_row = [
            _button(label, StatusCb(movie_id=movie_id, status=status))
            for status, label in texts.STATUS_LABELS.items()
            if status != item.status
        ]
        rows = [
            status_row,
            [
                _button(texts.RATE, AskRatingCb(movie_id=movie_id)),
                _button(texts.REMOVE, RemoveCb(movie_id=movie_id)),
            ],
        ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def rating(movie_id: UUID) -> InlineKeyboardMarkup:
    scores = [_button(str(s), RateCb(movie_id=movie_id, score=s)) for s in range(1, 11)]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            scores[:5],
            scores[5:],
            [_button(texts.CANCEL, RefreshMovieCb(movie_id=movie_id))],
        ]
    )


def removed(movie_id: UUID, previous: WatchStatus) -> InlineKeyboardMarkup:
    undo = _button(texts.UNDO, UndoRemoveCb(movie_id=movie_id, status=previous))
    card = movie_card(movie_id, None)
    return InlineKeyboardMarkup(inline_keyboard=[[undo], *card.inline_keyboard])


def watchlist(
    page: WatchlistPageDTO, status: WatchStatus | None, page_number: int
) -> InlineKeyboardMarkup:
    offset = page_number * LIST_PAGE_SIZE
    numbers = [
        _button(str(number), OpenMovieCb(movie_id=item.movie_id))
        for number, item in enumerate(page.items, start=offset + 1)
    ]
    rows = [numbers[:5], numbers[5:]] if numbers else []
    navigation = []
    if page_number > 0:
        navigation.append(_button("←", ListCb(status=status, page=page_number - 1)))
    if offset + len(page.items) < page.total:
        navigation.append(_button("→", ListCb(status=status, page=page_number + 1)))
    if navigation:
        rows.append(navigation)
    filters: list[tuple[str, WatchStatus | None]] = [(texts.FILTER_ALL, None)]
    filters += [(label, value) for value, label in texts.STATUS_LABELS.items()]
    rows.append(
        [
            _button(("• " if value == status else "") + label, ListCb(status=value))
            for label, value in filters
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])
