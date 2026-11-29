"""All user-facing texts of the bot (Russian) and pure rendering functions.

Messages use Telegram HTML: every value that comes from data is escaped.
"""

from collections.abc import Sequence
from enum import StrEnum
from html import escape

from apps.movies.core.ports.dto.movie import MovieDTO
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO


class SearchMode(StrEnum):
    NAME = "name"
    DESCRIPTION = "desc"


PLOT_LIMIT = 500

# Reply keyboard buttons: their texts are also what the handlers match on.
BUTTON_BY_NAME = "🔎 По названию"
BUTTON_BY_DESCRIPTION = "📖 По описанию"
BUTTON_MY_LIST = "📋 Мой список"

STATUS_LABELS: dict[WatchStatus, str] = {
    WatchStatus.WATCHING: "▶️ Смотрю",
    WatchStatus.PLANNED: "📌 Хочу посмотреть",
    WatchStatus.WATCHED: "✅ Посмотрел",
}
FILTER_ALL = "Все"

COMMANDS: dict[str, str] = {
    "start": "Начать",
    "list": "Мой список",
    "help": "Помощь",
}

HELP = (
    "Я помогаю искать фильмы и вести свой список.\n\n"
    f"<b>{BUTTON_BY_NAME}</b> — поиск по названию (пока только английские названия).\n"
    f"<b>{BUTTON_BY_DESCRIPTION}</b> — опиши сюжет своими словами, можно по-русски.\n"
    "Режим запоминается: дальше просто пиши запросы.\n\n"
    f"<b>{BUTTON_MY_LIST}</b> или /list — твой список с оценками.\n"
    "В карточке фильма можно добавить его в список, сменить статус и поставить "
    "оценку от 1 до 10."
)
ASK_NAME = "Введи название фильма (на английском)."
ASK_DESCRIPTION = "Опиши сюжет или сцену своими словами."
CHOOSE_MODE = "Как искать?"
MODE_BUTTONS: dict[SearchMode, str] = {
    SearchMode.NAME: "По названию",
    SearchMode.DESCRIPTION: "По описанию",
}
SEARCHING = "🔎 Ищу…"
NOTHING_FOUND: dict[SearchMode, str] = {
    SearchMode.NAME: (
        "Ничего не нашёл по названию. В каталоге пока только английские названия — "
        "попробуй по-английски или поищи по описанию."
    ),
    SearchMode.DESCRIPTION: "Ничего не нашёл. Попробуй описать сюжет иначе.",
}
NO_MORE_RESULTS = "Больше ничего не нашлось."
MORE_RESULTS = "Ещё 5"
RATE = "⭐ Оценить"
REMOVE = "🗑 Убрать из списка"
UNDO = "↩️ Вернуть"
CANCEL = "Отмена"
REMOVED_NOTE = "Убрано из списка."
EMPTY_LIST = "Список пуст. Найди фильм и добавь его из карточки."
EMPTY_FILTERED_LIST = "Здесь пока ничего нет."
API_UNAVAILABLE = "Сервис сейчас недоступен, попробуй чуть позже."
OUTDATED = "Это сообщение устарело, открой фильм заново."


def no_access(admin_contact: str) -> str:
    return f"Доступа нет. Напиши {escape(admin_contact)}, чтобы тебя добавили."


def welcome(name: str) -> str:
    return (
        f"Привет, {escape(name)}! Напиши, что хочешь посмотреть — "
        "по названию или по описанию сюжета. Кнопки внизу.\n\n/help — подробнее."
    )


def movie_title(title: str, year: int) -> str:
    return f"{escape(title)} ({year})"


def search_results(movies: Sequence[MovieDTO], first_number: int) -> str:
    lines = [
        f"{number}. {movie_title(movie.title, movie.release_year)}"
        for number, movie in enumerate(movies, start=first_number)
    ]
    return "\n".join(lines)


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return f"{cut}…"


def movie_card(
    movie: MovieDTO, item: WatchlistItemDTO | None, note: str | None = None
) -> str:
    lines = [f"<b>{movie_title(movie.title, movie.release_year)}</b>"]
    details = [
        ("Жанр", movie.genre),
        ("Режиссёр", movie.director),
        ("В ролях", movie.cast),
    ]
    lines += [f"{label}: {escape(value)}" for label, value in details if value]
    if movie.plot:
        lines += ["", escape(_truncate(movie.plot, PLOT_LIMIT))]
    if movie.wiki_page:
        lines += ["", f'<a href="{escape(movie.wiki_page)}">Википедия</a>']
    if item is not None:
        status = STATUS_LABELS[item.status]
        score = f" · ⭐ {item.my_score}" if item.my_score is not None else ""
        lines += ["", f"<b>В списке:</b> {status}{score}"]
    if note:
        lines += ["", f"<i>{escape(note)}</i>"]
    return "\n".join(lines)


def watchlist_page(
    page: WatchlistPageDTO, offset: int, status: WatchStatus | None
) -> str:
    if page.total == 0:
        return EMPTY_LIST if status is None else EMPTY_FILTERED_LIST
    header = "<b>Мой список</b>" + (
        f" · {STATUS_LABELS[status]}" if status is not None else ""
    )
    lines = [header]
    current: WatchStatus | None = None
    for number, item in enumerate(page.items, start=offset + 1):
        if item.status != current:
            current = item.status
            lines += ["", f"<b>{STATUS_LABELS[current]}</b>"]
        score = f" ⭐{item.my_score}" if item.my_score is not None else ""
        lines.append(f"{number}. {movie_title(item.title, item.release_year)}{score}")
    last = offset + len(page.items)
    if page.total > len(page.items):
        lines += ["", f"{offset + 1}–{last} из {page.total}"]
    return "\n".join(lines)
