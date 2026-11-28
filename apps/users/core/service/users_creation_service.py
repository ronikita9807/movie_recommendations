from apps.shared.core.ports.transactions import TransactionManager
from apps.users.core.domain.user import User
from apps.users.core.ports.comands.user import UserPublicCommand
from apps.users.core.ports.requires.users_repo import UsersRepository


class UsersCreationService:
    def __init__(
        self,
        users_repo: UsersRepository,
        transactions: TransactionManager,
    ) -> None:
        self._users_repo = users_repo
        self._transactions = transactions

    def create_user(self, command: UserPublicCommand) -> None:
        user = User(
            name=command.name,
            surname=command.surname,
            user_name=command.user_name,
            email=command.email,
        )
        with self._transactions.transaction():
            self._users_repo.save(user)

    def delete_users(self) -> None:
        with self._transactions.transaction():
            self._users_repo.delete()
