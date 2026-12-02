"""Import scenarios through the real aiogram dispatcher (Telegram and API faked)."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Message, Update, User

from apps.bot import texts
from apps.bot.api_client import MoviesApiClient
from apps.bot.handlers import build_router
from apps.bot.importing import parse_numbers
from apps.bot.keyboards import ImportRemoveCb, ImportStatusCb
from apps.bot.memory import BotMemory
from apps.tests.bot_fakes import CHAT, RecordingSession
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.text_import import WatchlistImportResultDTO

USER = User(id=42, is_bot=False, first_name="Harry", username="harry_potter")
USER_ID = str(uuid4())


def _candidate(title: str, year: int) -> dict[str, Any]:
    return {
        "movieId": str(uuid4()),
        "kind": "movie",
        "title": title,
        "titleRu": None,
        "releaseYear": year,
        "tmdbVotes": None,
    }


TITANIC = _candidate("Titanic", 1997)
HEAT = _candidate("Heat", 1995)
DUNE = _candidate("Dune", 2021)
RESULT: dict[str, Any] = {
    "added": [TITANIC, HEAT, DUNE],
    "alreadyInList": [],
    "notFound": ["Zzz"],
    "extractor": "claude",
    "llmLimitReached": False,
}


class FakeImportApi:
    def __init__(self, result: dict[str, Any] = RESULT) -> None:
        self.result = result
        self.imported: list[dict[str, Any]] = []
        self.removed: list[str] = []
        self.searched = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/telegram/login":
            return httpx.Response(
                200, json={"userId": USER_ID, "userName": "harry", "name": "Harry"}
            )
        if path.endswith("/watchlist/import"):
            self.imported.append(json.loads(request.content))
            return httpx.Response(200, json=self.result)
        if request.method == "DELETE" and "/watchlist/" in path:
            self.removed.append(path.rsplit("/", 1)[1])
            return httpx.Response(204)
        if path.startswith("/movies/"):
            self.searched = True
            return httpx.Response(200, json=[])
        return httpx.Response(500, text=f"unexpected {request.url}")


def _run(api: FakeImportApi, *updates: Update) -> RecordingSession:
    session = RecordingSession()

    async def scenario() -> None:
        bot = Bot(token="42:TEST", session=session)
        http = httpx.AsyncClient(
            transport=httpx.MockTransport(api), base_url="http://api"
        )
        dispatcher = Dispatcher()
        dispatcher.include_router(
            build_router(MoviesApiClient(http), BotMemory(), "@admin")
        )
        for update in updates:
            await dispatcher.feed_update(bot, update)

    asyncio.run(scenario())
    return session


def _message(text: str, update_id: int) -> Update:
    return Update(
        update_id=update_id,
        message=Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=CHAT,
            from_user=USER,
            text=text,
        ),
    )


def _callback(data: str, update_id: int) -> Update:
    message = Message(message_id=100, date=datetime.now(UTC), chat=CHAT, text="…")
    return Update(
        update_id=update_id,
        callback_query=CallbackQuery(
            id=str(update_id),
            from_user=USER,
            chat_instance="1",
            message=message,
            data=data,
        ),
    )


LIST_TEXT = "1. Титаник\n2. Heat\n3. Дюна\n4. Zzz"
WATCHED = ImportStatusCb(status=WatchStatus.WATCHED).pack()


def test_import_status_then_list_is_saved_at_once() -> None:
    api = FakeImportApi()

    session = _run(
        api, _message("/import", 1), _callback(WATCHED, 2), _message(LIST_TEXT, 3)
    )

    assert api.imported == [{"text": LIST_TEXT, "status": "watched"}]
    assert not api.searched
    result = WatchlistImportResultDTO.model_validate(RESULT)
    assert session.texts() == [
        texts.ASK_IMPORT_STATUS,
        texts.ask_import_list(WatchStatus.WATCHED),
        texts.IMPORTING,
        *texts.import_result(result),
    ]
    assert "1. Titanic (1997)" in session.texts()[-1]


def test_remove_extra_by_numbers_deletes_them_from_the_list() -> None:
    api = FakeImportApi()

    session = _run(
        api,
        _message("/import", 1),
        _callback(WATCHED, 2),
        _message(LIST_TEXT, 3),
        _callback(ImportRemoveCb(session=1).pack(), 4),
        _message("1, 3", 5),
    )

    assert api.removed == [TITANIC["movieId"], DUNE["movieId"]]
    assert session.texts()[-1] == texts.removed_from_list(["Titanic", "Dune"], 1)


def test_remove_bad_numbers_asks_again() -> None:
    api = FakeImportApi()

    session = _run(
        api,
        _message("/import", 1),
        _callback(WATCHED, 2),
        _message(LIST_TEXT, 3),
        _callback(ImportRemoveCb(session=1).pack(), 4),
        _message("убери титаник", 5),
        _message("2", 6),
    )

    assert texts.bad_numbers(3) in session.texts()
    assert api.removed == [HEAT["movieId"]]


def test_import_nothing_found_says_so() -> None:
    api = FakeImportApi({**RESULT, "added": [], "notFound": ["Zzz"]})

    session = _run(
        api, _message("/import", 1), _callback(WATCHED, 2), _message("Zzz", 3)
    )

    assert session.texts()[-1].startswith(texts.IMPORT_NOTHING_FOUND)


def test_menu_button_while_waiting_for_list_cancels_import() -> None:
    api = FakeImportApi()

    session = _run(
        api,
        _message("/import", 1),
        _callback(WATCHED, 2),
        _message(texts.BUTTON_BY_NAME, 3),
        _message("Titanic", 4),
    )

    assert api.imported == []
    assert api.searched
    assert texts.ASK_NAME in session.texts()


def test_text_without_import_is_not_imported() -> None:
    api = FakeImportApi()

    _run(api, _message(LIST_TEXT, 1))

    assert api.imported == []


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("3", {3}),
        ("1, 3 5", {1, 3, 5}),
        ("2-4", {2, 3, 4}),
        ("1 — 2, 5", {1, 2, 5}),
        ("0", None),
        ("6", None),
        ("4-2", None),
        ("три", None),
        ("", None),
    ],
)
def test_parse_numbers(text: str, numbers: set[int] | None) -> None:
    assert parse_numbers(text, total=5) == numbers
