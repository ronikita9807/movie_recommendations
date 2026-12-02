"""Import scenarios through the real aiogram dispatcher (Telegram and API faked)."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Message, Update, User

from apps.bot import texts
from apps.bot.api_client import MoviesApiClient
from apps.bot.handlers import build_router
from apps.bot.keyboards import ImportCancelCb, ImportPickCb, ImportStatusCb
from apps.bot.memory import BotMemory
from apps.tests.bot_fakes import CHAT, RecordingSession
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.text_import import ImportPreviewDTO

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
DUNE_2021, DUNE_1984 = _candidate("Dune", 2021), _candidate("Dune", 1984)
PREVIEW: dict[str, Any] = {
    "items": [
        {
            "query": "Титаник",
            "year": None,
            "status": "matched",
            "candidates": [TITANIC],
            "inList": False,
        },
        {
            "query": "Heat",
            "year": None,
            "status": "matched",
            "candidates": [HEAT],
            "inList": True,
        },
        {
            "query": "Дюна",
            "year": None,
            "status": "ambiguous",
            "candidates": [DUNE_2021, DUNE_1984],
            "inList": False,
        },
        {
            "query": "Zzz",
            "year": None,
            "status": "not_found",
            "candidates": [],
            "inList": False,
        },
    ],
    "extractor": "claude",
    "llmLimitReached": False,
}


class FakeImportApi:
    def __init__(self, preview: dict[str, Any] = PREVIEW) -> None:
        self.preview = preview
        self.imported: list[str] = []
        self.bulk: list[dict[str, Any]] = []
        self.searched = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/telegram/login":
            return httpx.Response(
                200, json={"userId": USER_ID, "userName": "harry", "name": "Harry"}
            )
        if path.endswith("/watchlist/import"):
            self.imported.append(json.loads(request.content)["text"])
            return httpx.Response(200, json=self.preview)
        if path.endswith("/watchlist/bulk"):
            body = json.loads(request.content)
            self.bulk.append(body)
            return httpx.Response(
                200, json={"added": len(body["movieIds"]), "skipped": 0}
            )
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


def test_import_resolves_ambiguous_then_adds_chosen_with_status() -> None:
    api = FakeImportApi()

    session = _run(
        api,
        _message("/import", 1),
        _message(LIST_TEXT, 2),
        _callback(ImportPickCb(session=1, item=2, choice=1).pack(), 3),
        _callback(ImportStatusCb(session=1, status=WatchStatus.WATCHED).pack(), 4),
    )

    assert api.imported == [LIST_TEXT]
    assert not api.searched
    assert api.bulk == [
        {"movieIds": [TITANIC["movieId"], DUNE_1984["movieId"]], "status": "watched"}
    ]
    summary = texts.import_summary(ImportPreviewDTO.model_validate(PREVIEW))
    assert session.texts() == [
        texts.ASK_IMPORT,
        texts.IMPORTING,
        summary,
        texts.import_question(ImportPreviewDTO.model_validate(PREVIEW).items[2], 1, 1),
        f"{texts.ASK_IMPORT_STATUS} Названий: 2.",
        texts.import_done(2, 0),
    ]
    assert "Titanic (1997)" in summary and "«Zzz»" in summary


def test_import_skip_ambiguous_adds_only_matched() -> None:
    api = FakeImportApi()

    _run(
        api,
        _message("📥 Импорт", 1),
        _message(LIST_TEXT, 2),
        _callback(ImportPickCb(session=1, item=2, choice=-1).pack(), 3),
        _callback(ImportStatusCb(session=1, status=WatchStatus.PLANNED).pack(), 4),
    )

    assert api.bulk == [{"movieIds": [TITANIC["movieId"]], "status": "planned"}]


def test_import_cancel_adds_nothing() -> None:
    api = FakeImportApi()

    session = _run(
        api,
        _message("/import", 1),
        _message(LIST_TEXT, 2),
        _callback(ImportCancelCb(session=1).pack(), 3),
        _callback(ImportStatusCb(session=1, status=WatchStatus.PLANNED).pack(), 4),
    )

    assert api.bulk == []
    assert texts.IMPORT_CANCELLED in session.texts()


def test_import_nothing_found_says_so() -> None:
    preview = {**PREVIEW, "items": [PREVIEW["items"][3]]}
    api = FakeImportApi(preview)

    session = _run(api, _message("/import", 1), _message("Zzz", 2))

    assert session.texts()[-1] == texts.IMPORT_NOTHING_FOUND


def test_menu_button_while_waiting_for_list_cancels_import() -> None:
    api = FakeImportApi()

    session = _run(
        api,
        _message("/import", 1),
        _message(texts.BUTTON_BY_NAME, 2),
        _message("Titanic", 3),
    )

    assert api.imported == []
    assert api.searched
    assert session.texts()[1] == texts.ASK_NAME


def test_text_without_import_is_not_imported() -> None:
    api = FakeImportApi()

    _run(api, _message(LIST_TEXT, 1))

    assert api.imported == []
