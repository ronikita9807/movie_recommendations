from pathlib import Path

import numpy as np
import pytest
from gensim.models import KeyedVectors

from apps.movies.core.service.vector_representation_service import (
    VectorRepresentationService,
)


@pytest.fixture(scope="module")
def service(tmp_path_factory: pytest.TempPathFactory) -> VectorRepresentationService:
    # Tiny word2vec file instead of the 3.4 GB GoogleNews model; spaCy is real.
    vectors = KeyedVectors(vector_size=3)
    vectors.add_vectors(
        ["cat", "dog", "run"],
        np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32),
    )
    path: Path = tmp_path_factory.mktemp("w2v") / "vectors.bin"
    vectors.save_word2vec_format(str(path), binary=True)
    return VectorRepresentationService(path)


def test_get_representation_averages_lemmas_without_stopwords(
    service: VectorRepresentationService,
) -> None:
    # "The"/"are" are stop words; "cats" -> "cat", "running" -> "run"
    result = service.get_representation("The cats are running")

    assert result == pytest.approx([0.5, 0.0, 0.5])


def test_get_representation_ignores_punctuation(
    service: VectorRepresentationService,
) -> None:
    # "," and "." are dropped; "Cats" -> "cat", "dogs" -> "dog"
    assert service.get_representation("Cats, dogs.") == pytest.approx([0.5, 0.5, 0.0])


def test_get_representation_unknown_words_returns_zero_vector(
    service: VectorRepresentationService,
) -> None:
    assert service.get_representation("Quantum spaceship") == [0.0, 0.0, 0.0]
