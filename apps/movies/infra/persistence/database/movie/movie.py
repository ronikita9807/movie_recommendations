from uuid import UUID

from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.base import Base


class MovieRow(Base):
    __tablename__ = "movie"

    movie_id: Mapped[UUID] = mapped_column(primary_key=True, index=True)
    # Columns are nullable in the DB schema (see migration 9f3d56275096), but the
    # application always writes values. TODO: make them NOT NULL with a migration.
    release_year: Mapped[int] = mapped_column(nullable=True)
    title: Mapped[str] = mapped_column(nullable=True)
    origin: Mapped[str] = mapped_column(nullable=True)
    director: Mapped[str] = mapped_column(nullable=True)
    cast: Mapped[str] = mapped_column(nullable=True)
    genre: Mapped[str] = mapped_column(nullable=True)
    wiki_page: Mapped[str] = mapped_column(nullable=True)
    plot: Mapped[str] = mapped_column(nullable=True)

    reviews: Mapped[list[ReviewRow]] = relationship(
        back_populates="movie",
        cascade="all, delete-orphan",
    )
