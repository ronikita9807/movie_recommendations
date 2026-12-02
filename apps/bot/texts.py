"""All user-facing texts of the bot (Russian) and pure rendering functions.

Messages use Telegram HTML: every value that comes from data is escaped.
"""

from collections.abc import Sequence
from enum import StrEnum
from html import escape

from apps.movies.core.domain.movie import TitleKind
from apps.movies.core.ports.dto.movie import MovieDTO
from apps.users.core.ports.dto.telegram_account import TelegramAccountDTO
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.text_import import (
    ImportItemDTO,
    ImportPreviewDTO,
    MatchStatus,
    TitleCandidateDTO,
)
from apps.watchlists.core.ports.dto.watchlist import WatchlistItemDTO, WatchlistPageDTO


class SearchMode(StrEnum):
    NAME = "name"
    DESCRIPTION = "desc"


PLOT_LIMIT = 500

# Reply keyboard buttons: their texts are also what the handlers match on.
BUTTON_BY_NAME = "🔎 По названию"
BUTTON_BY_DESCRIPTION = "📖 По описанию"
BUTTON_MY_LIST = "📋 Мой список"
BUTTON_IMPORT = "📥 Импорт"

STATUS_LABELS: dict[WatchStatus, str] = {
    WatchStatus.WATCHING: "▶️ Смотрю",
    WatchStatus.PLANNED: "📌 Хочу посмотреть",
    WatchStatus.WATCHED: "✅ Посмотрел",
}
FILTER_ALL = "Все"

COMMANDS: dict[str, str] = {
    "start": "Начать",
    "list": "Мой список",
    "import": "Импорт списка текстом",
    "help": "Помощь",
}

# Required by the TMDB API terms for non-commercial use.
TMDB_ATTRIBUTION = (
    'Данные о фильмах и сериалах: <a href="https://www.themoviedb.org">TMDB</a>. '
    "Бот использует TMDB API, но не одобрен и не сертифицирован TMDB."
)

HELP = (
    "Я помогаю искать фильмы и вести свой список.\n\n"
    f"<b>{BUTTON_BY_NAME}</b> — поиск по названию, по-русски или по-английски.\n"
    f"<b>{BUTTON_BY_DESCRIPTION}</b> — опиши сюжет своими словами, можно по-русски.\n"
    "Режим запоминается: дальше просто пиши запросы.\n\n"
    f"<b>{BUTTON_MY_LIST}</b> или /list — твой список с оценками.\n"
    "В карточке фильма можно добавить его в список, сменить статус и поставить "
    "оценку от 1 до 10.\n\n"
    f"<b>{BUTTON_IMPORT}</b> или /import — пришли свой список текстом, каждое "
    "название с новой строки: найду их в каталоге и добавлю.\n\n"
    f"{TMDB_ATTRIBUTION}"
)
ASK_NAME = "Введи название фильма или сериала — по-русски или по-английски."
ASK_DESCRIPTION = "Опиши сюжет или сцену своими словами."
CHOOSE_MODE = "Как искать?"
MODE_BUTTONS: dict[SearchMode, str] = {
    SearchMode.NAME: "По названию",
    SearchMode.DESCRIPTION: "По описанию",
}
SEARCHING = "🔎 Ищу…"
NOTHING_FOUND: dict[SearchMode, str] = {
    SearchMode.NAME: (
        "Ничего не нашёл по названию. Попробуй иначе или поищи по описанию."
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


def movie_title(
    title: str,
    year: int,
    title_ru: str | None = None,
    kind: TitleKind = TitleKind.MOVIE,
) -> str:
    """`Во все тяжкие (Breaking Bad, 2008) · сериал` or `Titanic (1997)`."""
    if title_ru and title_ru.casefold() != title.casefold():
        text = f"{escape(title_ru)} ({escape(title)}, {year})"
    else:
        text = f"{escape(title)} ({year})"
    return text + (" · сериал" if kind is TitleKind.SERIES else "")


def _seasons(count: int) -> str:
    if count % 10 == 1 and count % 100 != 11:
        word = "сезон"
    elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        word = "сезона"
    else:
        word = "сезонов"
    return f"{count} {word}"


def _tmdb_url(movie: MovieDTO) -> str | None:
    if movie.tmdb_id is None:
        return None
    path = "tv" if movie.kind is TitleKind.SERIES else "movie"
    return f"https://www.themoviedb.org/{path}/{movie.tmdb_id}"


def search_results(movies: Sequence[MovieDTO], first_number: int) -> str:
    lines = [
        f"{number}. "
        f"{movie_title(movie.title, movie.release_year, movie.title_ru, movie.kind)}"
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
    title = movie_title(movie.title, movie.release_year, movie.title_ru, movie.kind)
    lines = [f"<b>{title}</b>"]
    if movie.seasons_count:
        lines.append(_seasons(movie.seasons_count))
    details = [
        ("Жанр", movie.genre),
        ("Создатели" if movie.kind is TitleKind.SERIES else "Режиссёр", movie.director),
        ("В ролях", movie.cast),
    ]
    lines += [f"{label}: {escape(value)}" for label, value in details if value]
    if movie.tmdb_rating:
        lines.append(f"Рейтинг TMDB: {movie.tmdb_rating:.1f}")
    description = movie.overview_ru or movie.plot
    if description:
        lines += ["", escape(_truncate(description, PLOT_LIMIT))]
    links = [
        f'<a href="{escape(url)}">{label}</a>'
        for label, url in (("Википедия", movie.wiki_page), ("TMDB", _tmdb_url(movie)))
        if url
    ]
    if links:
        lines += ["", " · ".join(links)]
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
        title = movie_title(item.title, item.release_year, item.title_ru, item.kind)
        lines.append(f"{number}. {title}{score}")
    last = offset + len(page.items)
    if page.total > len(page.items):
        lines += ["", f"{offset + 1}–{last} из {page.total}"]
    return "\n".join(lines)


# --- import ------------------------------------------------------------------

ASK_IMPORT = (
    "Пришли список одним сообщением: каждое название с новой строки. Номера, "
    "годы, оценки и комментарии можно не убирать — разберусь."
)
IMPORTING = "📥 Разбираю список…"
IMPORT_NOTHING_FOUND = "Не нашёл в тексте ни одного фильма или сериала из каталога."
IMPORT_SKIP = "Пропустить"
IMPORT_NOTHING_TO_ADD = "Добавлять нечего: всё уже в списке."
IMPORT_CANCELLED = "Импорт отменён."
ASK_IMPORT_STATUS = "С каким статусом добавить?"
# Telegram messages are at most 4096 characters: long sections are cut.
IMPORT_SECTION_LIMIT = 15
IMPORT_TITLE_LIMIT = 40


def candidate_title(candidate: TitleCandidateDTO) -> str:
    """Shortened: also used as button text (Telegram cuts long buttons)."""
    title_ru = candidate.title_ru and _truncate(candidate.title_ru, IMPORT_TITLE_LIMIT)
    return movie_title(
        _truncate(candidate.title, IMPORT_TITLE_LIMIT),
        candidate.release_year,
        title_ru,
        candidate.kind,
    )


def _section(header: str, lines: Sequence[str]) -> list[str]:
    if not lines:
        return []
    shown = list(lines[:IMPORT_SECTION_LIMIT])
    if len(lines) > IMPORT_SECTION_LIMIT:
        shown.append(f"…и ещё {len(lines) - IMPORT_SECTION_LIMIT}")
    return ["", f"<b>{header} ({len(lines)}):</b>", *shown]


def _quoted(item: ImportItemDTO) -> str:
    return f"«{escape(_truncate(item.query, IMPORT_TITLE_LIMIT))}»"


def import_summary(preview: ImportPreviewDTO) -> str:
    def items(status: MatchStatus, in_list: bool = False) -> list[ImportItemDTO]:
        return [i for i in preview.items if i.status is status and i.in_list == in_list]

    lines = [f"📥 Нашёл в тексте названий: {len(preview.items)}"]
    lines += _section(
        "✅ Добавлю",
        [candidate_title(i.candidates[0]) for i in items(MatchStatus.MATCHED)],
    )
    if in_list := items(MatchStatus.MATCHED, in_list=True):
        lines += ["", f"<b>☑️ Уже в списке:</b> {len(in_list)}"]
    lines += _section("❓ Уточню", [_quoted(i) for i in items(MatchStatus.AMBIGUOUS)])
    lines += _section(
        "❌ Нет в каталоге", [_quoted(i) for i in items(MatchStatus.NOT_FOUND)]
    )
    if preview.llm_limit_reached:
        lines += [
            "",
            "<i>Умный разбор на сегодня исчерпан, разобрал по строкам — "
            "проверь результат.</i>",
        ]
    return "\n".join(lines)


def import_question(item: ImportItemDTO, number: int, total: int) -> str:
    return f"Уточни {number} из {total}: {_quoted(item)} — что из этого?"


def import_done(added: int, skipped: int) -> str:
    text = f"✅ Добавлено в список: {added}."
    if skipped:
        text += f" Уже были в списке: {skipped}."
    return text + "\n\n/list — посмотреть список."


# --- admin -----------------------------------------------------------------

ADMIN_COMMANDS: dict[str, str] = {
    "invite": "Дать доступ: /invite @ник",
    "users": "Кто имеет доступ",
    "revoke": "Забрать доступ: /revoke @ник",
}
INVITE_USAGE = "Напиши ники через пробел: /invite @nick1 @nick2"
REVOKE_USAGE = "Напиши ник: /revoke @nick — или выбери в /users."
NO_ACCOUNTS = "Доступа пока ни у кого нет. Пригласи: /invite @ник"
REVOKE_CONFIRM = "🗑 Да, удалить"
ACCOUNT_GONE = "Этого доступа уже нет."


def account_label(username: str | None, telegram_id: int | None) -> str:
    return f"@{username}" if username else f"id {telegram_id}"


def invite_results(
    invited: Sequence[str], existing: Sequence[str], invalid: Sequence[str]
) -> str:
    lines = []
    if invited:
        lines.append("✅ Доступ выдан: " + ", ".join(f"@{n}" for n in invited))
        lines.append("Пусть напишут боту /start.")
    if existing:
        lines.append("Уже были в списке: " + ", ".join(f"@{n}" for n in existing))
    if invalid:
        lines.append(
            "Не похоже на ник Telegram (5–32 символа: латиница, цифры, _): "
            + ", ".join(escape(n) for n in invalid)
        )
    return "\n".join(lines)


def accounts_list(accounts: Sequence[TelegramAccountDTO], note: str | None) -> str:
    if not accounts:
        lines = [NO_ACCOUNTS]
    else:
        lines = [f"<b>Доступ к боту</b> · {len(accounts)}", ""]
        for account in accounts:
            label = account_label(account.telegram_username, account.telegram_id)
            state = (
                f"заходил с {account.linked_at:%d.%m.%Y}"
                if account.linked_at
                else "ещё не заходил"
            )
            lines.append(f"{label} — {state}")
        lines += ["", "Чтобы забрать доступ, нажми на ник."]
    if note:
        lines += ["", f"<i>{escape(note)}</i>"]
    return "\n".join(lines)


def revoke_question(label: str, linked: bool) -> str:
    if not linked:
        return f"Отменить приглашение {label}?"
    return (
        f"Забрать доступ у {label}?\nЕго список и оценки удалятся <b>безвозвратно</b>."
    )


def revoked(label: str) -> str:
    return f"Доступ {label} удалён."


def not_in_accounts(username: str) -> str:
    return f"@{escape(username)} нет в списке доступа."
