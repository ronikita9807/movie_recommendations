from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.base import Base


class MovieRow(Base):
    """A title of the catalog (movie or series); see the Movie domain model."""

    __tablename__ = "movie"
    __table_args__ = (
        # Trigram indexes for the substring title search (ILIKE '%...%'); a btree
        # index cannot serve a pattern with a leading wildcard.
        Index(
            "ix_movie_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "ix_movie_title_ru_trgm",
            "title_ru",
            postgresql_using="gin",
            postgresql_ops={"title_ru": "gin_trgm_ops"},
        ),
        # TMDB numbers movies and series separately: the same id can be both.
        UniqueConstraint("kind", "tmdb_id", name="uq_movie_kind_tmdb_id"),
        # Must list the values of TitleKind.
        CheckConstraint("kind IN ('movie', 'series')", name="ck_movie_kind"),
    )

    movie_id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(server_default="movie")
    release_year: Mapped[int]
    title: Mapped[str]
    origin: Mapped[str | None]
    director: Mapped[str | None]
    cast: Mapped[str | None]
    genre: Mapped[str | None]
    wiki_page: Mapped[str | None]
    plot: Mapped[str | None]
    tmdb_id: Mapped[int | None]
    imdb_id: Mapped[str | None]
    title_ru: Mapped[str | None]
    overview_ru: Mapped[str | None]
    tmdb_rating: Mapped[float | None]
    tmdb_votes: Mapped[int | None]
    seasons_count: Mapped[int | None]
    tmdb_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    reviews: Mapped[list[ReviewRow]] = relationship(
        back_populates="movie",
        cascade="all, delete-orphan",
    )
