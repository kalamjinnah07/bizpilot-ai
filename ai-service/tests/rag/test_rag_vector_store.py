import numpy as np
import pytest
from conftest import ingest_pdf

from app.rag.access import DEMO_PRINCIPAL
from app.rag.store import sqlite_vectors
from app.rag.store.vector_base import ChunkKey, IncompatibleEmbeddingError, VectorStore

MODEL = "test-model"
TEXTS = ["alpha one.", "bravo two.", "charlie three.", "delta four.", "echo five."]


@pytest.fixture
def doc(core):
    """A document whose five chunks exist, so vectors can be attached to them directly."""
    from app.rag.ingestion.chunker import chunk_pages
    from app.rag.ingestion.extractor import ExtractedPage

    record = ingest_pdf(core, ["placeholder text for the pdf"])
    pages = [ExtractedPage(1, " ".join(TEXTS), "ok")]
    chunks = [
        type("C", (), dict(document_id=record.document_id, chunk_index=i, page_number=1, start_offset=i, end_offset=i + 1, text=t))
        for i, t in enumerate(TEXTS)
    ]
    core.index.replace_document_content(record.document_id, pages, chunks)
    return record


def vectors(rows):
    return np.array(rows, dtype=np.float32)


def finish(core, doc):
    core.index.mark_indexed(doc.document_id, "fp")


def test_sqlite_store_satisfies_the_interface(core) -> None:
    store: VectorStore = core.vectors
    for name in ("ensure_compatible", "upsert", "delete_document", "search", "count"):
        assert callable(getattr(store, name))


def test_exact_cosine_matches_numpy_brute_force(core, doc) -> None:
    rng = np.random.default_rng(7)
    matrix = rng.normal(size=(5, 16)).astype(np.float32)
    core.vectors.upsert(doc.document_id, range(5), matrix, model_id=MODEL)
    finish(core, doc)
    query = rng.normal(size=16).astype(np.float32)

    hits = core.vectors.search(query, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=5, min_score=-1.0)

    expected = (matrix / np.linalg.norm(matrix, axis=1, keepdims=True)) @ (query / np.linalg.norm(query))
    order = np.argsort(-expected)
    assert [h.key.chunk_index for h in hits] == order.tolist()
    assert [h.score for h in hits] == pytest.approx(expected[order].tolist(), abs=1e-5)
    assert all(h.key.document_id == doc.document_id for h in hits)


def test_ranking_top_k_and_min_score(core, doc) -> None:
    rows = [[1, 0], [0.9, 0.1], [0, 1], [-1, 0], [0.7, 0.7]]
    core.vectors.upsert(doc.document_id, range(5), vectors(rows), model_id=MODEL)
    finish(core, doc)
    q = vectors([1, 0])

    ranked = core.vectors.search(q, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=10, min_score=-1.0)
    assert [h.key.chunk_index for h in ranked] == [0, 1, 4, 2, 3]
    assert ranked[0].score == pytest.approx(1.0) and ranked[-1].score == pytest.approx(-1.0)

    assert [h.key.chunk_index for h in core.vectors.search(q, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=2, min_score=-1.0)] == [0, 1]
    assert [h.key.chunk_index for h in core.vectors.search(q, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=10, min_score=0.5)] == [0, 1, 4]
    assert core.vectors.search(q, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=0, min_score=0.0) == []


def test_ties_are_broken_deterministically(core, doc) -> None:
    core.vectors.upsert(doc.document_id, range(3), vectors([[1, 0]] * 3), model_id=MODEL)
    finish(core, doc)
    hits = core.vectors.search(vectors([1, 0]), principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=3, min_score=0.0)
    assert [h.key.chunk_index for h in hits] == [0, 1, 2]


def test_batching_gives_the_same_answer(core, doc, monkeypatch) -> None:
    rng = np.random.default_rng(1)
    core.vectors.upsert(doc.document_id, range(5), rng.normal(size=(5, 8)).astype(np.float32), model_id=MODEL)
    finish(core, doc)
    q = rng.normal(size=8).astype(np.float32)
    whole = core.vectors.search(q, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=3, min_score=-1.0)
    monkeypatch.setattr(sqlite_vectors, "_BATCH_ROWS", 2)
    assert core.vectors.search(q, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=3, min_score=-1.0) == whole


def test_upsert_is_idempotent(core, doc) -> None:
    for _ in range(3):
        core.vectors.upsert(doc.document_id, range(5), vectors([[i + 1, 1] for i in range(5)]), model_id=MODEL)
    assert core.vectors.count() == 5


def test_zero_vector_scores_zero_without_errors(core, doc) -> None:
    core.vectors.upsert(doc.document_id, [0], vectors([[0, 0]]), model_id=MODEL)
    finish(core, doc)
    hit = core.vectors.search(vectors([1, 0]), principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=1, min_score=-1.0)[0]
    assert hit.score == 0.0


def test_empty_index_returns_nothing_for_any_model(core) -> None:
    assert core.vectors.search(vectors([1, 0, 0]), principal=DEMO_PRINCIPAL, model_id="anything", top_k=5, min_score=0.0) == []
    assert core.vectors.count() == 0


def test_model_is_locked_on_first_use_and_mismatches_are_rejected(core, doc) -> None:
    core.vectors.upsert(doc.document_id, [0], vectors([[1, 0, 0]]), model_id="model-a")
    finish(core, doc)

    with pytest.raises(IncompatibleEmbeddingError):
        core.vectors.upsert(doc.document_id, [1], vectors([[1, 0, 0]]), model_id="model-b")  # other model, same size
    with pytest.raises(IncompatibleEmbeddingError):
        core.vectors.upsert(doc.document_id, [1], vectors([[1, 0]]), model_id="model-a")  # same model, other dimension
    with pytest.raises(IncompatibleEmbeddingError):
        core.vectors.ensure_compatible("model-b", 3)
    with pytest.raises(IncompatibleEmbeddingError):
        core.vectors.search(vectors([1, 0, 0]), principal=DEMO_PRINCIPAL, model_id="model-b", top_k=1, min_score=0.0)
    with pytest.raises(IncompatibleEmbeddingError):
        core.vectors.search(vectors([1, 0]), principal=DEMO_PRINCIPAL, model_id="model-a", top_k=1, min_score=0.0)

    assert core.vectors.count() == 1  # nothing was mixed in
    core.vectors.ensure_compatible("model-a", 3)  # the original model still works


@pytest.mark.parametrize(
    "bad",
    [np.array([[np.nan, 1.0]], dtype=np.float32), np.array([[np.inf, 1.0]], dtype=np.float32), np.zeros((1, 0), dtype=np.float32),
     np.zeros((2, 3), dtype=np.float32), np.zeros(3, dtype=np.float32)],
)
def test_invalid_vectors_are_rejected(core, doc, bad) -> None:
    with pytest.raises(ValueError):
        core.vectors.upsert(doc.document_id, [0], bad, model_id=MODEL)
    assert core.vectors.count() == 0


def test_vector_for_a_missing_chunk_is_rejected(core, doc) -> None:
    with pytest.raises(ValueError):
        core.vectors.upsert(doc.document_id, [99], vectors([[1, 0]]), model_id=MODEL)
    assert core.vectors.count() == 0


def test_invalid_query_vectors_are_rejected(core, doc) -> None:
    core.vectors.upsert(doc.document_id, [0], vectors([[1, 0]]), model_id=MODEL)
    for bad in (vectors([np.nan, 1]), vectors([[1, 0]])):
        with pytest.raises(ValueError):
            core.vectors.search(bad, principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=1, min_score=0.0)


def test_corrupt_blobs_are_skipped_not_fatal(core, doc) -> None:
    core.vectors.upsert(doc.document_id, [0, 1], vectors([[1, 0], [0, 1]]), model_id=MODEL)
    finish(core, doc)
    with core.database.connect() as connection:
        connection.execute("UPDATE chunk_vectors SET vector = ? WHERE chunk_id = (SELECT MIN(chunk_id) FROM chunk_vectors)", (b"\x00\x01",))
    hits = core.vectors.search(vectors([0, 1]), principal=DEMO_PRINCIPAL, model_id=MODEL, top_k=5, min_score=-1.0)
    assert [h.key for h in hits] == [ChunkKey(doc.document_id, 1)]


def test_delete_document_removes_only_that_documents_vectors(core, doc) -> None:
    core.vectors.upsert(doc.document_id, [0, 1], vectors([[1, 0], [0, 1]]), model_id=MODEL)
    core.vectors.delete_document("another-document")
    assert core.vectors.count() == 2
    core.vectors.delete_document(doc.document_id)
    assert core.vectors.count() == 0
