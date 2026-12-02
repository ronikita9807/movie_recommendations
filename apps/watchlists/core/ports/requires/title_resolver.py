from collections.abc import Sequence
from typing import Protocol

from apps.watchlists.core.ports.dto.text_import import TitleChoice, TitleResolution


class TitleResolver(Protocol):
    def resolve(self, choices: Sequence[TitleChoice]) -> TitleResolution:
        """For every choice, the candidate that is the same movie or series as
        the title from the list, or None. One call for all of them.

        Raise LlmUnavailableError if it failed."""
        ...
