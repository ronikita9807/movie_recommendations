from uuid import UUID

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.base import Base


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("user_name", name="uq_users_user_name"),)

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    surname: Mapped[str | None]
    user_name: Mapped[str]
    email: Mapped[str | None]

    reviews: Mapped[list[ReviewRow]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
