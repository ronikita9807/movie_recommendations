from datetime import datetime
from typing import Protocol
from uuid import UUID

from apps.watchlists.core.domain.text_import import Extractor, TextImport


class TextImportsRepository(Protocol):
    def add(self, text_import: TextImport) -> None:
        """Raise NotFoundError if the user does not exist."""
        ...

    def count_since(
        self, user_id: UUID, extractor: Extractor, since: datetime
    ) -> int: ...
