from contextlib import AbstractContextManager
from typing import Protocol


class TransactionManager(Protocol):
    def transaction(self) -> AbstractContextManager[None]:
        """Open a unit of work: commit on success, roll back on error.

        Nested calls join the outer transaction instead of opening a new one.
        """
        ...
