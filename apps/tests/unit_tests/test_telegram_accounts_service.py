from uuid import uuid4

import pytest

from apps.shared.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    ObjectExistsException,
)
from apps.tests.fakes import (
    FakeTransactionManager,
    InMemoryTelegramAccountsRepository,
    InMemoryUsersRepository,
)
from apps.users.core.domain.user import User
from apps.users.core.ports.commands.telegram_account import (
    TelegramInvitePublicCommand,
    TelegramLoginPublicCommand,
)
from apps.users.core.service.telegram_accounts_service import TelegramAccountsService


class _Setup:
    def __init__(self) -> None:
        transactions = FakeTransactionManager()
        self.accounts = InMemoryTelegramAccountsRepository(transactions)
        self.users = InMemoryUsersRepository(transactions)
        self.users.on_delete.append(self.accounts)
        self.service = TelegramAccountsService(
            telegram_accounts_repo=self.accounts,
            users_repo=self.users,
            transactions=transactions,
        )

    def invite(self, username: str = "harry_potter") -> None:
        self.service.invite(TelegramInvitePublicCommand(telegram_username=username))


def _login(telegram_id: int = 42, username: str | None = "harry_potter"):
    return TelegramLoginPublicCommand(
        telegram_id=telegram_id, telegram_username=username, first_name="Harry"
    )


def test_login_first_time_with_invite_creates_user_and_links() -> None:
    setup = _Setup()
    setup.invite("@Harry_Potter")

    result = setup.service.login(_login())

    assert (result.user_name, result.name) == ("harry_potter", "Harry")
    account = setup.accounts.get_by_telegram_id(42)
    assert account is not None and account.user_id == result.user_id
    assert setup.users.users[result.user_id].email is None


def test_login_again_returns_same_user_even_with_new_username() -> None:
    setup = _Setup()
    setup.invite()
    first = setup.service.login(_login())

    again = setup.service.login(_login(username="new_nickname"))

    assert again.user_id == first.user_id
    assert len(setup.users.users) == 1


def test_login_user_name_taken_adds_suffix() -> None:
    setup = _Setup()
    setup.users.users[uuid4()] = User(name="Other", user_name="harry_potter")
    setup.invite()

    result = setup.service.login(_login())

    assert result.user_name == "harry_potter_2"


@pytest.mark.parametrize("username", [None, "not_invited"])
def test_login_without_invite_raises_forbidden(username: str | None) -> None:
    setup = _Setup()
    setup.invite()

    with pytest.raises(ForbiddenError):
        setup.service.login(_login(username=username))

    assert setup.users.users == {}


def test_login_invite_already_used_by_other_telegram_user_raises_forbidden() -> None:
    setup = _Setup()
    setup.invite()
    setup.service.login(_login(telegram_id=42))

    with pytest.raises(ForbiddenError):
        setup.service.login(_login(telegram_id=43))


def test_invite_same_username_twice_raises() -> None:
    setup = _Setup()
    setup.invite()

    with pytest.raises(ObjectExistsException):
        setup.invite("@HARRY_POTTER")


def test_revoke_linked_account_deletes_user_and_account() -> None:
    setup = _Setup()
    setup.invite()
    user_id = setup.service.login(_login()).user_id
    account = setup.accounts.get_by_telegram_id(42)
    assert account is not None

    setup.service.revoke(account.id)

    assert setup.users.get(user_id) is None
    assert setup.accounts.accounts == {}


def test_revoke_invite_deletes_only_invite() -> None:
    setup = _Setup()
    setup.invite()
    (account_id,) = setup.accounts.accounts

    setup.service.revoke(account_id)

    assert setup.accounts.accounts == {}


def test_revoke_missing_raises_not_found() -> None:
    with pytest.raises(NotFoundError):
        _Setup().service.revoke(uuid4())
