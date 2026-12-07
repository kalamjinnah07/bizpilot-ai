import numpy as np
import pytest

from app.rag.embeddings import EmbeddingProvider, HashEmbeddingProvider


def test_hash_provider_satisfies_interface() -> None:
    assert isinstance(HashEmbeddingProvider(), EmbeddingProvider)


def test_model_id_and_dimension() -> None:
    provider = HashEmbeddingProvider(dimension=64)
    assert provider.dimension == 64
    assert provider.model_id == "hash-v1-64"


def test_embeddings_are_deterministic_and_shaped() -> None:
    a = HashEmbeddingProvider(128).embed_documents(["Invoice is overdue", "Task completed"])
    b = HashEmbeddingProvider(128).embed_documents(["Invoice is overdue", "Task completed"])
    assert a.shape == (2, 128)
    assert a.dtype == np.float32
    assert np.array_equal(a, b)


def test_vectors_are_normalised() -> None:
    vector = HashEmbeddingProvider().embed_query("refund policy for customers")
    assert vector.shape == (256,)
    assert np.linalg.norm(vector) == pytest.approx(1.0, abs=1e-5)


def test_query_matches_document_embedding() -> None:
    provider = HashEmbeddingProvider()
    text = "payment terms are net thirty days"
    assert np.array_equal(provider.embed_query(text), provider.embed_documents([text])[0])


def test_case_and_punctuation_are_ignored() -> None:
    provider = HashEmbeddingProvider()
    assert np.array_equal(provider.embed_query("Refund Policy!"), provider.embed_query("refund, policy"))


def test_related_text_scores_higher_than_unrelated() -> None:
    provider = HashEmbeddingProvider(512)
    docs = provider.embed_documents(
        [
            "Refunds are issued within fourteen days of the return request.",
            "The office kitchen is cleaned every Friday afternoon.",
        ]
    )
    scores = docs @ provider.embed_query("How many days until a refund is issued?")
    assert scores[0] > scores[1]


def test_empty_inputs() -> None:
    provider = HashEmbeddingProvider(32)
    assert provider.embed_documents([]).shape == (0, 32)
    assert not provider.embed_query("").any()
    assert not provider.embed_query("   ...   ").any()


@pytest.mark.parametrize("dimension", [0, 7, 4097, -1])
def test_invalid_dimension_is_rejected(dimension: int) -> None:
    with pytest.raises(ValueError):
        HashEmbeddingProvider(dimension)
