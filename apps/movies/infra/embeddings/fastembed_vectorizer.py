"""TextVectorizer on a local ONNX embedding model (fastembed, no torch)."""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol

import numpy as np
from fastembed import TextEmbedding

# google/embeddinggemma-300m: multilingual (100+ languages), so Russian queries
# find movies by their English plots. Chosen by an offline evaluation on the
# movie plots (see README). Changing the model or DIMENSIONS changes every
# vector: the column size must match (migration) and vectors must be recomputed.
MODEL_NAME = "google/embeddinggemma-300m"
# Prompts the model was trained with for retrieval (see its model card).
QUERY_PREFIX = "task: search result | query: "
DOCUMENT_PREFIX = "title: none | text: "
# Matryoshka model: the leading components form a smaller embedding, but 512/256
# dimensions lost noticeably on Russian queries (MRR 0.83 -> 0.73 / 0.71).
DIMENSIONS = 768
# Plots are truncated to this many tokens. The model accepts 2048, but on this
# dataset 512 kept the search quality (MRR 0.934 vs 0.939) while the full
# catalogue takes ~1 h instead of ~5 h and peak memory 2 GB instead of 8 GB
# (median plot: 375 tokens; 40% are longer than 512).
MAX_TOKENS = 512
# Texts per model call. Plots are sorted by length first, so a batch is padded
# only up to similar lengths.
BATCH_SIZE = 16


class EmbeddingModel(Protocol):
    def embed(
        self, documents: str | Iterable[str], batch_size: int = 256
    ) -> Iterable[np.ndarray]: ...


class FastEmbedVectorizer:
    def __init__(
        self,
        model: EmbeddingModel,
        *,
        dimensions: int = DIMENSIONS,
        query_prefix: str = QUERY_PREFIX,
        document_prefix: str = DOCUMENT_PREFIX,
        batch_size: int = BATCH_SIZE,
    ) -> None:
        self._model = model
        self._dimensions = dimensions
        self._query_prefix = query_prefix
        self._document_prefix = document_prefix
        self._batch_size = batch_size

    def embed_query(self, text: str) -> list[float]:
        return self._embed([self._query_prefix + text])[0]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        # Longest first: a too-long batch fails right away, not after an hour.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]), reverse=True)
        vectors = self._embed([self._document_prefix + texts[i] for i in order])
        result: list[list[float]] = [[] for _ in texts]
        for position, index in enumerate(order):
            result[index] = vectors[position]
        return result

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        matrix = np.array(
            list(self._model.embed(texts, batch_size=self._batch_size)),
            dtype=np.float32,
        )[:, : self._dimensions]
        # Re-normalize after truncating to fewer dimensions.
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return (matrix / np.maximum(norms, 1e-12)).tolist()


def create_fastembed_vectorizer(
    cache_dir: Path, max_tokens: int = MAX_TOKENS
) -> FastEmbedVectorizer:
    """Load the model, downloading it (~1.2 GB) into `cache_dir` on first use."""
    model = TextEmbedding(MODEL_NAME, cache_dir=str(cache_dir))
    # fastembed has no public option for the truncation length.
    model.model.tokenizer.enable_truncation(max_length=max_tokens)  # type: ignore[attr-defined]
    return FastEmbedVectorizer(model)
