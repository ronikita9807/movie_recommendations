from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.shared.infra.persistence.database.base import Base

if TYPE_CHECKING:
    # MovieRow and UserRow import ReviewRow at runtime; import back only for typing
    from apps.movies.infra.persistence.database.movie.movie import MovieRow
    from apps.users.infra.persistence.database.user.user import UserRow


class ReviewRow(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", name="uq_reviews_user_id_movie_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"),
    )
    movie_id: Mapped[UUID] = mapped_column(
        ForeignKey("movie.movie_id", ondelete="CASCADE"),
    )
    # Nullable in the DB schema, while the domain model requires text.
    # TODO: decide whether text is optional and align schema and domain.
    text: Mapped[str] = mapped_column(nullable=True)
    score: Mapped[int]

    user: Mapped["UserRow"] = relationship(back_populates="reviews")
    movie: Mapped["MovieRow"] = relationship(back_populates="reviews")
