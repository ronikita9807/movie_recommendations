from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import UUID4, Field

from apps.shared.core.domain.base import BaseDomainModel


class WatchStatus(StrEnum):
    PLANNED = "planned"
    WATCHING = "watching"
    WATCHED = "watched"


def _now() -> datetime:
    return datetime.now(UTC)


class WatchlistEntry(BaseDomainModel):
    """A movie in the user's list; one entry per user and movie."""

    id: UUID4 = Field(default_factory=uuid4)
    user_id: UUID4
    movie_id: UUID4
    status: WatchStatus
    added_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    def change_status(self, status: WatchStatus) -> None:
        if status != self.status:
            self.status = status
            self.updated_at = _now()
