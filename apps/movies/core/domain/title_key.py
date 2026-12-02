import re
import unicodedata

_NOT_ALNUM = re.compile(r"[\W_]+")


def title_key(title: str) -> str:
    """Titles compared by letters and digits only: sources differ in dashes
    ("Part 1" after "–" vs "-"), quotes, spacing and case. Accents are kept
    (NFKC only unifies the forms)."""
    return _NOT_ALNUM.sub("", unicodedata.normalize("NFKC", title).casefold())
