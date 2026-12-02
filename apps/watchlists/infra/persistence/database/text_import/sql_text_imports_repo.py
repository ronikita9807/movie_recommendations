from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from apps.shared.core.exceptions import NotFoundError
from apps.shared.infra.persistence.database.errors import (
    FOREIGN_KEY_VIOLATION,
    is_violation,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.watchlists.core.domain.text_import import Extractor, TextImport
from apps.watchlists.core.ports.requires.text_imports_repo import (
    TextImportsRepository,
)
from apps.watchlists.infra.persistence.database.text_import.serializer import (
    serialize_text_import,
)
from apps.watchlists.infra.persistence.database.text_import.text_import import (
    TextImportRow,
)


class PostgreSQLTextImportsRepository(TextImportsRepository):
    """Works inside a transaction opened by the calling service."""

    def __init__(self, session_manager: DatabaseSessionManager) -> None:
        self._db = session_manager

    def add(self, text_import: TextImport) -> None:
        self._db.session.add(serialize_text_import(text_import))
        try:
            self._db.session.flush()
        except IntegrityError as error:
            if is_violation(error, FOREIGN_KEY_VIOLATION):
                raise NotFoundError("User not found") from error
            raise

    def count_since(self, user_id: UUID, extractor: Extractor, since: datetime) -> int:
        stmt = select(func.count()).where(
            TextImportRow.user_id == user_id,
            TextImportRow.extractor == extractor.value,
            TextImportRow.created_at >= since,
        )
        return self._db.session.execute(stmt).scalar_one()
