from typing import Protocol


class TextVectorizer(Protocol):
    def get_representation(self, text: str) -> list[float]: ...
