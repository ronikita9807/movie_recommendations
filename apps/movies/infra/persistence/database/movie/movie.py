from uuid import UUID

from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.base import Base


class MovieRow(Base):
    __tablename__ = "movie"

    movie_id: Mapped[UUID] = mapped_column(primary_key=True)
    release_year: Mapped[int]
    title: Mapped[str]
    origin: Mapped[str]
    director: Mapped[str]
    cast: Mapped[str]
    genre: Mapped[str]
    wiki_page: Mapped[str]
    plot: Mapped[str]

    reviews: Mapped[list[ReviewRow]] = relationship(
        back_populates="movie",
        cascade="all, delete-orphan",
    )
