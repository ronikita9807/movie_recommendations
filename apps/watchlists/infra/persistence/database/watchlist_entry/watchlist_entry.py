from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from apps.shared.infra.persistence.database.base import Base


class WatchlistEntryRow(Base):
    __tablename__ = "watchlist_entry"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "movie_id", name="uq_watchlist_entry_user_id_movie_id"
        ),
        # Must list the values of WatchStatus; a new status needs a migration.
        CheckConstraint(
            "status IN ('planned', 'watching', 'watched')",
            name="ck_watchlist_entry_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE")
    )
    # Indexed: deleting movies cascades here by movie_id.
    movie_id: Mapped[UUID] = mapped_column(
        ForeignKey("movie.movie_id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str]
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
