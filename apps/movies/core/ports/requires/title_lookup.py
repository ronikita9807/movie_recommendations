from collections.abc import Sequence
from typing import Protocol


class TitleLookup(Protocol):
    def lookup(self, queries: Sequence[str]) -> int:
        """Add titles matching the queries from the external catalog; return
        how many were added. Never fails: 0 if the catalog is unavailable."""
        ...
