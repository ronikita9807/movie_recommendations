from uuid import uuid4

import pytest
from pydantic import ValidationError

from apps.users.core.domain.telegram_account import TelegramAccount


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("@Harry_Potter", "harry_potter"), ("  ron_weasley ", "ron_weasley")],
)
def test_username_normalized_to_lowercase_without_at(raw: str, expected: str) -> None:
    assert TelegramAccount(telegram_username=raw).telegram_username == expected


@pytest.mark.parametrize("raw", ["abc", "x" * 33, "harry potter", "гарри_поттер", ""])
def test_username_invalid_raises(raw: str) -> None:
    with pytest.raises(ValidationError):
        TelegramAccount(telegram_username=raw)


def test_account_without_username_and_id_is_invalid() -> None:
    with pytest.raises(ValidationError):
        TelegramAccount()


def test_partially_linked_account_is_invalid() -> None:
    with pytest.raises(ValidationError, match="set together"):
        TelegramAccount(telegram_username="harry_potter", telegram_id=42)


def test_linked_to_sets_id_user_and_date_together() -> None:
    invite = TelegramAccount(telegram_username="harry_potter")
    user_id = uuid4()

    linked = invite.linked_to(42, user_id)

    assert (linked.id, linked.telegram_id, linked.user_id) == (invite.id, 42, user_id)
    assert linked.linked_at is not None
    assert not invite.is_linked


def test_linked_to_already_linked_raises() -> None:
    linked = TelegramAccount(telegram_username="harry_potter").linked_to(42, uuid4())

    with pytest.raises(ValueError, match="already linked"):
        linked.linked_to(43, uuid4())
