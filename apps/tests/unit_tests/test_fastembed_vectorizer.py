from collections.abc import Iterable

import numpy as np
import pytest

from apps.movies.infra.embeddings.fastembed_vectorizer import FastEmbedVectorizer


class RecordingModel:
    """Stand-in for fastembed's TextEmbedding: vector = [len(text), 1, 0, 0]."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(
        self, documents: str | Iterable[str], batch_size: int = 256
    ) -> Iterable[np.ndarray]:
        texts = [documents] if isinstance(documents, str) else list(documents)
        self.calls.append(texts)
        return [np.array([len(text), 1.0, 0.0, 0.0]) for text in texts]


def _vectorizer(model: RecordingModel, dimensions: int = 4) -> FastEmbedVectorizer:
    return FastEmbedVectorizer(
        model, dimensions=dimensions, query_prefix="q: ", document_prefix="d: "
    )


def test_embed_query_adds_query_prefix_and_normalizes() -> None:
    model = RecordingModel()

    vector = _vectorizer(model).embed_query("abc")

    assert model.calls == [["q: abc"]]
    assert vector == pytest.approx([6 / np.sqrt(37), 1 / np.sqrt(37), 0.0, 0.0])


def test_embed_documents_keeps_input_order() -> None:
    model = RecordingModel()
    texts = ["a", "a much longer plot", "mid plot"]

    vectors = _vectorizer(model).embed_documents(texts)

    # The model gets the texts longest first (less padding per batch)...
    assert model.calls == [["d: a much longer plot", "d: mid plot", "d: a"]]
    # ...but the vectors come back in the input order.
    lengths = [len("d: " + text) for text in texts]
    assert [v[0] / v[1] for v in vectors] == pytest.approx(lengths)


def test_embed_truncates_dimensions_and_renormalizes() -> None:
    vectors = _vectorizer(RecordingModel(), dimensions=2).embed_documents(["abcd"])

    assert len(vectors[0]) == 2
    assert np.linalg.norm(vectors[0]) == pytest.approx(1.0)


def test_embed_documents_empty_input_skips_model() -> None:
    model = RecordingModel()

    assert _vectorizer(model).embed_documents([]) == []
    assert model.calls == []
