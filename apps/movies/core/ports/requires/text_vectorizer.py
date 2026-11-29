from collections.abc import Sequence
from typing import Protocol


class TextVectorizer(Protocol):
    """Text embeddings for semantic search.

    Queries and documents are embedded separately: retrieval models encode the
    short search query and the long text being searched differently.
    """

    def embed_query(self, text: str) -> list[float]: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in the same order."""
        ...
