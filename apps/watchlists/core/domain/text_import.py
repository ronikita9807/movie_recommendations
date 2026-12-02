from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated
from uuid import uuid4

from pydantic import UUID4, Field

from apps.shared.core.domain.base import BaseDomainModel

Count = Annotated[int, Field(ge=0)]


class Extractor(StrEnum):
    """How titles were taken out of the text."""

    CLAUDE = "claude"
    # Line by line, without an LLM: no key, Claude failed or the limit is used up
    LINES = "lines"


def _now() -> datetime:
    return datetime.now(UTC)


class TextImport(BaseDomainModel):
    """One parsed list: for the daily Claude limit and the cost of imports."""

    id: UUID4 = Field(default_factory=uuid4)
    user_id: UUID4
    extractor: Extractor
    titles_count: Count
    input_tokens: Count = 0
    output_tokens: Count = 0
    created_at: datetime = Field(default_factory=_now)
