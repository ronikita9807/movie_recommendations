from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from apps.shared.infra.persistence.database.base import Base


class TelegramAccountRow(Base):
    __tablename__ = "telegram_account"
    __table_args__ = (
        UniqueConstraint(
            "telegram_username", name="uq_telegram_account_telegram_username"
        ),
        UniqueConstraint("telegram_id", name="uq_telegram_account_telegram_id"),
        UniqueConstraint("user_id", name="uq_telegram_account_user_id"),
        # Same invariants as the TelegramAccount domain model.
        CheckConstraint(
            "telegram_username IS NOT NULL OR telegram_id IS NOT NULL",
            name="ck_telegram_account_has_identifier",
        ),
        CheckConstraint(
            "(telegram_id IS NULL) = (user_id IS NULL)"
            " AND (telegram_id IS NULL) = (linked_at IS NULL)",
            name="ck_telegram_account_linked_together",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    telegram_username: Mapped[str | None]
    telegram_id: Mapped[int | None] = mapped_column(BigInteger)
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
