from uuid import UUID

from apps.shared.core.exceptions import ForbiddenError, NotFoundError
from apps.shared.core.ports.transactions import TransactionManager
from apps.users.core.domain.telegram_account import TelegramAccount
from apps.users.core.domain.user import User
from apps.users.core.ports.commands.telegram_account import (
    TelegramInvitePublicCommand,
    TelegramLoginPublicCommand,
)
from apps.users.core.ports.dto.telegram_account import TelegramLoginDTO
from apps.users.core.ports.requires.telegram_accounts_repo import (
    TelegramAccountsRepository,
)
from apps.users.core.ports.requires.users_repo import UsersRepository


class TelegramAccountsService:
    """Access to the bot: invites by Telegram username and login on /start."""

    def __init__(
        self,
        telegram_accounts_repo: TelegramAccountsRepository,
        users_repo: UsersRepository,
        transactions: TransactionManager,
    ) -> None:
        self._accounts = telegram_accounts_repo
        self._users = users_repo
        self._transactions = transactions

    def invite(self, command: TelegramInvitePublicCommand) -> UUID:
        account = TelegramAccount(telegram_username=command.telegram_username)
        with self._transactions.transaction():
            self._accounts.add(account)
        return account.id

    def revoke(self, account_id: UUID) -> None:
        """Remove the access; a linked user is deleted with their reviews and
        watchlist (the account goes away by ON DELETE CASCADE)."""
        with self._transactions.transaction():
            account = self._accounts.get(account_id)
            if account is None:
                raise NotFoundError("Telegram account not found")
            if account.user_id is not None:
                self._users.delete_one(account.user_id)
            else:
                self._accounts.delete_one(account_id)

    def login(self, command: TelegramLoginPublicCommand) -> TelegramLoginDTO:
        """Find the user by Telegram id; on the first /start link the invite
        for the username and create the user. Raise ForbiddenError otherwise."""
        with self._transactions.transaction():
            account = self._accounts.get_by_telegram_id(command.telegram_id)
            if account is not None and account.user_id is not None:
                return self._login_result(account.user_id)

            invite = (
                self._accounts.get_invite_for_update(command.telegram_username)
                if command.telegram_username is not None
                else None
            )
            if invite is None or command.telegram_username is None:
                raise ForbiddenError("No access to the bot")

            user = User(
                name=command.first_name,
                user_name=self._free_user_name(command.telegram_username),
            )
            self._users.save(user)
            self._accounts.update(invite.linked_to(command.telegram_id, user.user_id))
            return TelegramLoginDTO(
                user_id=user.user_id, user_name=user.user_name, name=user.name
            )

    def _login_result(self, user_id: UUID) -> TelegramLoginDTO:
        user = self._users.get(user_id)
        if user is None:  # FK + ON DELETE CASCADE make this unreachable
            raise NotFoundError("User not found")
        return TelegramLoginDTO(
            user_id=user.user_id, user_name=user.user_name, name=user.name
        )

    def _free_user_name(self, base: str) -> str:
        """`base`, or `base_2`, `base_3`... if taken by a user created via the API.

        The UNIQUE constraint on users.user_name still guards against races.
        """
        candidate, suffix = base, 2
        while self._users.user_name_taken(candidate):
            candidate, suffix = f"{base}_{suffix}", suffix + 1
        return candidate
