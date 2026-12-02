"""Admin scenarios through the real aiogram dispatcher (Telegram and API faked)."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
from aiogram import Bot, Dispatcher
from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, Update, User

from apps.bot import texts
from apps.bot.admin import build_admin_router
from apps.bot.api_client import MoviesApiClient
from apps.bot.handlers import build_router
from apps.bot.keyboards import AskRevokeCb, RevokeCb
from apps.bot.memory import BotMemory
from apps.tests.bot_fakes import CHAT, RecordingSession

ADMIN = User(id=42, is_bot=False, first_name="Admin", username="the_admin")
STRANGER = User(id=7, is_bot=False, first_name="Eve", username="eve_eve")
HARRY_TELEGRAM_ID = 1001


class FakeAccountsApi:
    """/telegram-accounts with state; login lets nobody in."""

    def __init__(self) -> None:
        self.accounts: dict[UUID, dict[str, Any]] = {}
        self.calls: list[str] = []

    def add(self, username: str, telegram_id: int | None = None) -> UUID:
        account_id = uuid4()
        self.accounts[account_id] = {
            "telegramAccountId": str(account_id),
            "telegramUsername": username,
            "telegramId": telegram_id,
            "userId": str(uuid4()) if telegram_id else None,
            "createdAt": "2026-11-29T20:00:00Z",
            "linkedAt": "2026-11-30T21:00:00Z" if telegram_id else None,
        }
        return account_id

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(f"{request.method} {path}")
        if path == "/telegram/login":
            return httpx.Response(403, json={"detail": "No access"})
        if path == "/telegram-accounts" and request.method == "GET":
            return httpx.Response(200, json=list(self.accounts.values()))
        if path == "/telegram-accounts" and request.method == "POST":
            username = json.loads(request.content)["telegramUsername"]
            if any(a["telegramUsername"] == username for a in self.accounts.values()):
                return httpx.Response(400, json={"detail": "exists"})
            self.add(username)
            return httpx.Response(201, json={"message": "Invite created"})
        if path.startswith("/telegram-accounts/") and request.method == "DELETE":
            del self.accounts[UUID(path.rsplit("/", 1)[1])]
            return httpx.Response(204)
        return httpx.Response(500, text=f"unexpected {request.url}")


def _run(
    api: FakeAccountsApi, *updates: Update, memory: BotMemory | None = None
) -> RecordingSession:
    session = RecordingSession()

    async def scenario() -> None:
        bot = Bot(token="42:TEST", session=session)
        http = httpx.AsyncClient(
            transport=httpx.MockTransport(api), base_url="http://api"
        )
        client, bot_memory = MoviesApiClient(http), memory or BotMemory()
        dispatcher = Dispatcher()
        dispatcher.include_routers(
            build_admin_router(client, bot_memory, {ADMIN.id}),
            build_router(client, bot_memory, "@admin"),
        )
        for update in updates:
            await dispatcher.feed_update(bot, update)

    asyncio.run(scenario())
    return session


def _message(text: str, user: User = ADMIN, update_id: int = 1) -> Update:
    return Update(
        update_id=update_id,
        message=Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=CHAT,
            from_user=user,
            text=text,
        ),
    )


def _callback(data: str, update_id: int = 2) -> Update:
    message = Message(message_id=100, date=datetime.now(UTC), chat=CHAT, text="…")
    return Update(
        update_id=update_id,
        callback_query=CallbackQuery(
            id=str(update_id),
            from_user=ADMIN,
            chat_instance="1",
            message=message,
            data=data,
        ),
    )


def test_invite_normalizes_names_and_reports_existing_and_invalid() -> None:
    api = FakeAccountsApi()
    api.add("harry_potter")

    session = _run(api, _message("/invite @Ron_Weasley, @harry_potter bad!"))

    assert session.texts() == [
        texts.invite_results(["ron_weasley"], ["harry_potter"], ["bad!"])
    ]
    assert [a["telegramUsername"] for a in api.accounts.values()] == [
        "harry_potter",
        "ron_weasley",
    ]


def test_invite_without_names_shows_usage() -> None:
    session = _run(FakeAccountsApi(), _message("/invite"))

    assert session.texts() == [texts.INVITE_USAGE]


def test_admin_commands_from_non_admin_need_access() -> None:
    api = FakeAccountsApi()

    session = _run(api, _message("/invite @someone", user=STRANGER))

    assert session.texts() == [texts.no_access("@admin")]
    assert "POST /telegram-accounts" not in api.calls


def test_users_lists_accounts_with_revoke_buttons() -> None:
    api = FakeAccountsApi()
    api.add("harry_potter", HARRY_TELEGRAM_ID)
    pending = api.add("ron_weasley")

    session = _run(api, _message("/users"))

    (call,) = session.calls
    assert isinstance(call, SendMessage)
    assert "@harry_potter — заходил с 30.11.2026" in call.text
    assert "@ron_weasley — ещё не заходил" in call.text
    assert isinstance(call.reply_markup, InlineKeyboardMarkup)
    buttons = [b for row in call.reply_markup.inline_keyboard for b in row]
    assert buttons[1].callback_data == AskRevokeCb(account_id=pending).pack()


def test_revoke_asks_confirmation_then_deletes_and_forgets_user() -> None:
    api = FakeAccountsApi()
    account_id = api.add("harry_potter", HARRY_TELEGRAM_ID)
    memory = BotMemory(users={HARRY_TELEGRAM_ID: uuid4()})

    session = _run(
        api,
        _message("/revoke @Harry_Potter"),
        _callback(RevokeCb(account_id=account_id).pack()),
        memory=memory,
    )

    question, result = session.texts()
    assert question == texts.revoke_question("@harry_potter", linked=True)
    assert texts.revoked("@harry_potter") in result
    assert isinstance(session.calls[-1], EditMessageText)
    assert api.accounts == {}
    assert HARRY_TELEGRAM_ID not in memory.users


def test_revoke_unknown_username_says_so() -> None:
    session = _run(FakeAccountsApi(), _message("/revoke @nobody_here"))

    assert session.texts() == [texts.not_in_accounts("nobody_here")]


def test_revoke_already_deleted_account_alerts() -> None:
    api = FakeAccountsApi()

    session = _run(api, _callback(RevokeCb(account_id=uuid4()).pack()))

    assert session.texts() == []
    assert not any(call.startswith("DELETE") for call in api.calls)
