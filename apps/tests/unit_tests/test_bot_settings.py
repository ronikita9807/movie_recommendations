import pytest

from apps.shared.settings import BotSettings


def test_admin_telegram_ids_comma_separated_parsed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:TEST")
    monkeypatch.setenv("API_KEY", "x" * 16)
    monkeypatch.setenv("ADMIN_TELEGRAM_IDS", "123, 456,")

    settings = BotSettings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.admin_telegram_ids == {123, 456}


def test_admin_telegram_ids_default_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "42:TEST")
    monkeypatch.setenv("API_KEY", "x" * 16)
    monkeypatch.delenv("ADMIN_TELEGRAM_IDS", raising=False)

    settings = BotSettings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.admin_telegram_ids == frozenset()
