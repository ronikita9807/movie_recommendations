from uuid import UUID

from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.base import Base


class UserRow(Base):
    __tablename__ = "users"

    user_id: Mapped[UUID] = mapped_column(primary_key=True, index=True)
    # Columns are nullable in the DB schema (see migration 531ec7cd0f65), but the
    # application always writes values. TODO: make them NOT NULL with a migration.
    name: Mapped[str] = mapped_column(nullable=True)
    surname: Mapped[str] = mapped_column(nullable=True)
    user_name: Mapped[str] = mapped_column(nullable=True)
    email: Mapped[str] = mapped_column(nullable=True)

    reviews: Mapped[list[ReviewRow]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
