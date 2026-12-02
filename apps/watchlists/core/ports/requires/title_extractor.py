from typing import Protocol

from apps.watchlists.core.ports.dto.text_import import TitleExtraction


class LlmUnavailableError(Exception):
    """The LLM could not do its job (network, API error, cut-off answer); the
    caller falls back to the rules without it."""


class TitleExtractor(Protocol):
    def extract(self, text: str) -> TitleExtraction:
        """Titles mentioned in `text`, in order of appearance.

        Raise LlmUnavailableError if extraction failed."""
        ...
