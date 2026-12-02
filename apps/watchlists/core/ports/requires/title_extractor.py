from typing import Protocol

from apps.watchlists.core.ports.dto.text_import import TitleExtraction


class TitleExtractorUnavailableError(Exception):
    """The extractor could not do its job (network, API error, cut-off answer);
    the caller falls back to the line parser."""


class TitleExtractor(Protocol):
    def extract(self, text: str) -> TitleExtraction:
        """Titles mentioned in `text`, in order of appearance.

        Raise TitleExtractorUnavailableError if extraction failed."""
        ...
