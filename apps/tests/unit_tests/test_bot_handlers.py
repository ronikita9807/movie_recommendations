"""Bot scenarios through the real aiogram dispatcher: Telegram and our API are
replaced by fakes, so the middleware, filters and handlers run as in production."""

import asyncio
import json
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import EditMessageText, GetMe, SendMessage, TelegramMethod
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from apps.bot import texts
from apps.bot.api_client import MoviesApiClient
from apps.bot.handlers import build_router
from apps.bot.keyboards import ModeCb
from apps.bot.memory import BotMemory
from apps.bot.texts import SearchMode

TELEGRAM_USER = User(id=42, is_bot=False, first_name="Harry", username="harry_potter")
CHAT = Chat(id=42, type="private")
USER_ID = str(uuid4())
MOVIE = {
    "movieId": str(uuid4()),
    "releaseYear": 1997,
    "title": "Titanic",
    "origin": "American",
    "director": "James Cameron",
    "cast": "Leonardo DiCaprio",
    "genre": "drama",
    "wikiPage": "https://en.wikipedia.org/wiki/Titanic",
    "plot": "A ship.",
    "kind": "movie",
    "titleRu": None,
    "overviewRu": None,
    "tmdbId": None,
    "imdbId": None,
    "tmdbRating": None,
    "seasonsCount": None,
}


class RecordingSession(BaseSession):
    """Fake Telegram Bot API: records calls and returns minimal results."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[TelegramMethod[Any]] = []

    # Any: results of different Bot API methods have different types.
    async def make_request(
        self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None
    ) -> Any:
        self.calls.append(method)
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="Bot", username="test_bot")
        if isinstance(method, SendMessage | EditMessageText):
            return Message(
                message_id=len(self.calls),
                date=datetime.now(UTC),
                chat=CHAT,
                text=method.text,
            ).as_(bot)
        return True

    async def close(self) -> None:
        pass

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes]:
        raise NotImplementedError
        yield b""

    def texts(self) -> list[str]:
        return [
            str(call.text)
            for call in self.calls
            if isinstance(call, SendMessage | EditMessageText)
        ]


class FakeApi:
    """Answers the endpoints the scenarios use; records request paths."""

    def __init__(self, invited: bool = True) -> None:
        self.invited = invited
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == "/telegram/login":
            if not self.invited:
                return httpx.Response(403, json={"detail": "No access"})
            body = json.loads(request.content)
            name = body["telegramUsername"]
            return httpx.Response(
                200, json={"userId": USER_ID, "userName": name, "name": "Harry"}
            )
        if request.url.path.startswith("/movies/by_name/"):
            return httpx.Response(200, json=[MOVIE])
        return httpx.Response(500, text=f"unexpected {request.url}")


def _run(api: FakeApi, *updates: Update) -> RecordingSession:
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


def _message(text: str, update_id: int = 1) -> Update:
    return Update(
        update_id=update_id,
        message=Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=CHAT,
            from_user=TELEGRAM_USER,
            text=text,
        ),
    )


def _callback(data: str, update_id: int) -> Update:
    message = Message(
        message_id=100, date=datetime.now(UTC), chat=CHAT, text=texts.CHOOSE_MODE
    )
    return Update(
        update_id=update_id,
        callback_query=CallbackQuery(
            id=str(update_id),
            from_user=TELEGRAM_USER,
            chat_instance="1",
            message=message,
            data=data,
        ),
    )


def test_start_without_invite_answers_no_access_with_contact() -> None:
    session = _run(FakeApi(invited=False), _message("/start"))

    assert session.texts() == [texts.no_access("@admin")]


def test_start_with_invite_logs_in_and_welcomes() -> None:
    api = FakeApi()

    session = _run(api, _message("/start"))

    assert session.texts() == [texts.welcome("Harry")]
    assert api.paths == ["/telegram/login"]


def test_login_once_per_process() -> None:
    api = FakeApi()

    _run(api, _message("/start", 1), _message("/help", 2))

    assert api.paths.count("/telegram/login") == 1


def test_query_without_mode_asks_mode_then_searches_same_text() -> None:
    api = FakeApi()
    choose_name = ModeCb(mode=SearchMode.NAME).pack()

    session = _run(api, _message("Titanic", 1), _callback(choose_name, 2))

    assert session.texts() == [
        texts.CHOOSE_MODE,
        texts.SEARCHING,
        "1. Titanic (1997)",
    ]
    assert "/movies/by_name/Titanic" in api.paths


def test_mode_button_then_query_searches_by_name() -> None:
    api = FakeApi()

    session = _run(api, _message(texts.BUTTON_BY_NAME, 1), _message("Titanic", 2))

    assert session.texts() == [texts.ASK_NAME, texts.SEARCHING, "1. Titanic (1997)"]
