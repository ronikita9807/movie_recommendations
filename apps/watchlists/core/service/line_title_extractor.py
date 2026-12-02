"""Fallback title extraction without an LLM: one title per line."""

import re

from apps.watchlists.core.ports.dto.text_import import ExtractedTitle, TitleExtraction

MAX_TITLE_LENGTH = 200

# "1. ", "12) " — but not "1917" or "2012", which are titles.
_NUMBERING = re.compile(r"^\d{1,3}[.)]\s+")
# Bullets, emoji and other marks before the title; "(" and quotes are kept:
# "(500) Days of Summer", «Брат».
_LEADING_MARKS = re.compile(r"^[^\w(«\"'„“]+")
# "9/10", "8.5 / 10", "⭐8", "★★★★"
_SCORE = re.compile(r"\d{1,2}(?:[.,]\d)?\s*/\s*10\b|[⭐★☆]+\s*\d{0,2}")
# A comment after the title: "Титаник — пересмотреть", "Heat | 1995"
_TAIL = re.compile(r"\s+[—–\-|]\s+.*$")
# "(1997)", "[1997]" anywhere, or ", 1997" at the end
_YEAR = re.compile(r"[(\[](\d{4})[)\]]|,\s*(\d{4})\s*$")
_EDGE_PUNCTUATION = " \t.,;:!?«»\"'„“”"
_MIN_YEAR, _MAX_YEAR = 1880, 2100


def parse_line(line: str) -> ExtractedTitle | None:
    """`3. «Титаник» (1997) — 9/10` -> Титаник, 1997; None for empty lines and
    headers ("Фильмы:")."""
    text = line.strip()
    if not text or text.endswith(":"):
        return None
    text = _NUMBERING.sub("", text)
    text = _LEADING_MARKS.sub("", text)
    text = _SCORE.sub("", text)
    year: int | None = None
    if match := _YEAR.search(text):
        value = int(match.group(1) or match.group(2))
        if _MIN_YEAR <= value <= _MAX_YEAR:
            year = value
            text = text[: match.start()] + text[match.end() :]
    text = _TAIL.sub("", text).strip(_EDGE_PUNCTUATION)
    text = re.sub(r"\s{2,}", " ", text)
    if not text:
        return None
    return ExtractedTitle(title=text[:MAX_TITLE_LENGTH], year=year)


class LineTitleExtractor:
    """TitleExtractor that never fails: each non-empty line is a title."""

    def extract(self, text: str) -> TitleExtraction:
        titles = [title for line in text.splitlines() if (title := parse_line(line))]
        return TitleExtraction(titles=titles)
