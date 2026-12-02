from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from apps.shared.infra.persistence.database.base import Base


class TextImportRow(Base):
    __tablename__ = "text_import"
    __table_args__ = (
        # Must list the values of Extractor; a new one needs a migration.
        CheckConstraint(
            "extractor IN ('claude', 'lines')", name="ck_text_import_extractor"
        ),
        # The daily limit counts a user's recent imports.
        Index("ix_text_import_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE")
    )
    extractor: Mapped[str]
    titles_count: Mapped[int]
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
