import numpy as np
import pytest
from conftest import index_doc, ingest_pdf, make_search

from app.rag.access import DEMO_PRINCIPAL, Principal
from app.rag.embeddings.hash_provider import HashEmbeddingProvider
from app.rag.indexing import IndexingError
from app.rag.retrieval import HybridRetriever, reciprocal_rank_fusion
from app.rag.store.vector_base import ChunkKey, IncompatibleEmbeddingError

A, B, C, D = (ChunkKey("doc", i) for i in range(4))

REFUND = "Refund policy: customers may request a refund within fourteen days of purchase."
SHIPPING = "Shipping terms: parcels are delivered within five business days."
WARRANTY = "Warranty: all devices carry a two year manufacturer warranty."


# ---- reciprocal rank fusion --------------------------------------------------------------------


def test_rrf_scores_follow_the_formula() -> None:
    fused = dict(reciprocal_rank_fusion([[A, B, C], [B, C, D]], k=60))
    assert fused[A] == pytest.approx(1 / 61)
    assert fused[B] == pytest.approx(1 / 62 + 1 / 61)
    assert fused[C] == pytest.approx(1 / 63 + 1 / 62)
    assert fused[D] == pytest.approx(1 / 63)


def test_rrf_rewards_agreement_between_rankers() -> None:
    # B is second in both lists; A is first in only one. Agreement beats a single top rank.
    assert [key for key, _ in reciprocal_rank_fusion([[A, B], [C, B]])][0] == B


def test_rrf_ties_are_deterministic() -> None:
    first = reciprocal_rank_fusion([[A], [B]])
    assert [k for k, _ in first] == [A, B]  # equal score and equal best rank -> document/chunk order
    assert [k for k, _ in reciprocal_rank_fusion([[B], [A]])] == [A, B]


def test_rrf_handles_empty_and_single_rankings() -> None:
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []
    assert [k for k, _ in reciprocal_rank_fusion([[C, A], []])] == [C, A]


def test_rrf_counts_a_repeated_item_once_per_ranking() -> None:
    fused = dict(reciprocal_rank_fusion([[A, A, B]], k=10))
    assert fused[A] == pytest.approx(1 / 11) and fused[B] == pytest.approx(1 / 13)


def test_rrf_smaller_k_sharpens_the_top_ranks() -> None:
    sharp = dict(reciprocal_rank_fusion([[A, B]], k=1))
    flat = dict(reciprocal_rank_fusion([[A, B]], k=1000))
    assert sharp[A] / sharp[B] > flat[A] / flat[B]
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([[A]], k=0)


# ---- end-to-end retrieval over the temporary SQLite index --------------------------------------


@pytest.fixture
def library(core, search):
    doc = ingest_pdf(core, [REFUND, SHIPPING, WARRANTY], "handbook.pdf")
    index_doc(search, doc.document_id)
    return doc


def test_results_carry_source_metadata_and_scores(search, library) -> None:
    results = search.retriever.search("refund within fourteen days", DEMO_PRINCIPAL)

    top = results[0]
    assert top.document_id == library.document_id
    assert top.document_name == "handbook.pdf"
    assert top.page_number == 1 and top.chunk_index == 0
    assert top.text == REFUND[top.start_offset : top.end_offset]
    assert "refund" in top.text.lower()
    assert top.score > 0 and top.vector_score is not None and top.keyword_score is not None
    assert top.vector_rank == 1 and top.keyword_rank == 1


def test_page_numbers_follow_the_source_page(search, library) -> None:
    by_topic = {
        "shipping parcels delivered business days": 2,
        "two year manufacturer warranty devices": 3,
    }
    for query, page in by_topic.items():
        assert search.retriever.search(query, DEMO_PRINCIPAL)[0].page_number == page


def test_keyword_retrieval_finds_text_vectors_would_rank_low(core, search) -> None:
    doc = ingest_pdf(core, ["Invoice INV-2048 was issued to Nova Labs on the first of March.", "General remarks about nothing in particular."])
    index_doc(search, doc.document_id)
    results = search.retriever.search("INV-2048", DEMO_PRINCIPAL, min_score=0.99)  # vector floor excludes everything

    assert results and results[0].page_number == 1
    assert results[0].keyword_score is not None and results[0].vector_score is None


def test_vector_retrieval_works_without_keyword_matches(core, search) -> None:
    doc = ingest_pdf(core, [REFUND, SHIPPING])
    index_doc(search, doc.document_id)
    embedder = search.embedder
    # Hash vectors are word-hash based: a query made of other tokens that collide in the same
    # buckets is not realistic, so assert the vector ranking path directly through the store.
    hits = core.vectors.search(embedder.embed_query(REFUND), principal=DEMO_PRINCIPAL, model_id=embedder.model_id, top_k=2, min_score=0.0)
    assert hits[0].key == ChunkKey(doc.document_id, 0) and hits[0].score == pytest.approx(1.0, abs=1e-5)
    assert core.index.keyword_search("zzzunmatchedzzz", DEMO_PRINCIPAL, 5) == []


def test_fused_ranking_prefers_chunks_found_by_both_rankers(core, search) -> None:
    doc = ingest_pdf(core, [
        "refund refund refund",                    # strong keyword match, short
        "customers request a refund within days",  # matches both keyword and vector well
        "completely different words here",
    ])
    index_doc(search, doc.document_id)
    results = search.retriever.search("customers request a refund within days", DEMO_PRINCIPAL)
    assert results[0].page_number == 2
    assert results[0].vector_rank is not None and results[0].keyword_rank is not None
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_top_k_limits_results(search, library) -> None:
    assert len(search.retriever.search("within days terms policy warranty", DEMO_PRINCIPAL, top_k=1)) == 1
    assert len(search.retriever.search("within days terms policy warranty", DEMO_PRINCIPAL, top_k=2)) <= 2
    assert search.retriever.search("refund", DEMO_PRINCIPAL, top_k=0) == []


def test_min_score_filters_vector_candidates(core, search) -> None:
    doc = ingest_pdf(core, [REFUND, SHIPPING])
    index_doc(search, doc.document_id)
    loose = search.retriever.search("business days", DEMO_PRINCIPAL, min_score=0.0)
    strict = search.retriever.search("business days", DEMO_PRINCIPAL, min_score=0.9)
    assert len(strict) <= len(loose)
    assert all(r.vector_score is None or r.vector_score >= 0.9 for r in strict)
    assert all(r.vector_score is None or r.vector_score >= 0.0 for r in loose)


def test_empty_index_and_blank_queries_return_nothing(core, search) -> None:
    assert search.retriever.search("anything at all", DEMO_PRINCIPAL) == []
    ingest_pdf(core, [REFUND])  # uploaded, never indexed
    assert search.retriever.search("refund", DEMO_PRINCIPAL) == []
    for blank in ("", "   ", "!!!"):
        assert search.retriever.search(blank, DEMO_PRINCIPAL) == []


def test_results_never_cross_principals(core, search, library) -> None:
    outsider = Principal("intruder", "demo-workspace")
    assert search.retriever.search("refund policy", outsider) == []
    assert search.retriever.search("refund policy", DEMO_PRINCIPAL)


def test_deleted_documents_do_not_appear(core, search, library) -> None:
    assert search.retriever.search("refund", DEMO_PRINCIPAL)
    search.indexer.delete(library.document_id)
    assert search.retriever.search("refund", DEMO_PRINCIPAL) == []
    with pytest.raises(IndexingError) as info:
        search.indexer.delete(library.document_id)
    assert info.value.code == "not_found"


def test_orphaned_chunks_without_a_document_row_cannot_surface(core, search, library) -> None:
    with core.database.connect() as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("DELETE FROM documents WHERE document_id = ?", (library.document_id,))
    assert search.retriever.search("refund", DEMO_PRINCIPAL) == []  # joins on documents hide orphans


def test_search_does_not_depend_on_the_uploaded_file_remaining(core, search, library) -> None:
    (core.storage.uploads_dir / library.storage_name).unlink()
    assert search.retriever.search("refund", DEMO_PRINCIPAL)  # text lives in the index, not the PDF


# ---- indexing: idempotency and model compatibility ---------------------------------------------


def test_indexing_twice_creates_no_duplicates(core, search, library) -> None:
    before = core.index.counts()
    again = index_doc(search, library.document_id)
    forced = index_doc(search, library.document_id, force=True)
    assert again.status == "already_indexed" and forced.status == "indexed"
    assert core.index.counts() == before
    results = search.retriever.search("refund policy fourteen days", DEMO_PRINCIPAL, top_k=10)
    assert len({(r.document_id, r.chunk_index) for r in results}) == len(results)


def test_unchanged_documents_are_not_re_embedded(core) -> None:
    calls = {"n": 0}

    class Counting(HashEmbeddingProvider):
        def embed_documents(self, texts):
            calls["n"] += 1
            return super().embed_documents(texts)

    search = make_search(core, Counting(256))
    doc = ingest_pdf(core, [REFUND])
    index_doc(search, doc.document_id)
    index_doc(search, doc.document_id)
    assert calls["n"] == 1
    index_doc(search, doc.document_id, force=True)
    assert calls["n"] == 2


def test_chunk_settings_change_triggers_reindex_without_duplicates(core, search, tmp_path) -> None:
    long_text = " ".join(f"sentence number {i} about refunds." for i in range(40))
    doc = ingest_pdf(core, [long_text])
    index_doc(search, doc.document_id)
    first_chunks = core.index.chunk_count(doc.document_id)

    core.text_service._chunk_size, core.text_service._chunk_overlap = 400, 50
    changed = index_doc(search, doc.document_id)

    assert changed.status == "indexed"
    assert 0 < core.index.chunk_count(doc.document_id) < first_chunks
    assert core.index.counts()["chunks"] == core.vectors.count() == core.index.chunk_count(doc.document_id)


def test_different_embedding_model_is_rejected_and_old_index_survives(core, search, library) -> None:
    before = core.index.counts()
    other_model = make_search(core, HashEmbeddingProvider(128))  # different model id and dimension

    with pytest.raises(IndexingError) as info:
        index_doc(other_model, ingest_pdf(core, ["A second document about parcels."], "second.pdf").document_id)
    assert info.value.code == "embedding_model_mismatch"

    with pytest.raises(IndexingError) as info:
        index_doc(other_model, library.document_id, force=True)
    assert info.value.code == "embedding_model_mismatch"

    assert core.index.counts()["chunks"] == before["chunks"] and core.vectors.count() == before["chunk_vectors"]
    assert search.retriever.search("refund", DEMO_PRINCIPAL)  # still searchable with the original model
    with pytest.raises(IncompatibleEmbeddingError):
        other_model.retriever.search("refund", DEMO_PRINCIPAL)


def test_same_dimension_but_different_model_name_is_rejected(core, search, library) -> None:
    class Renamed(HashEmbeddingProvider):
        @property
        def model_id(self) -> str:
            return "another-256-dim-model"

    with pytest.raises(IncompatibleEmbeddingError):
        make_search(core, Renamed(256)).retriever.search("refund", DEMO_PRINCIPAL)


def test_reset_allows_switching_models(core, search, library) -> None:
    core.index.reset_index()
    other = make_search(core, HashEmbeddingProvider(128))
    result = index_doc(other, library.document_id)
    assert result.embedding_dimension == 128 and result.status == "indexed"
    assert other.retriever.search("refund", DEMO_PRINCIPAL)


def test_embedding_failures_leave_state_untouched(core, search, library) -> None:
    class Broken(HashEmbeddingProvider):
        def embed_documents(self, texts):
            raise RuntimeError("secret internal detail")

    broken = make_search(core, Broken(256))
    before = core.index.counts()
    with pytest.raises(IndexingError) as info:
        index_doc(broken, library.document_id, force=True)
    assert info.value.code == "embedding_failed" and "secret" not in str(info.value.message)
    assert core.index.counts() == before
    assert core.index.get_index_state(library.document_id)[0] == "indexed"


def test_wrong_shaped_embeddings_are_rejected(core, search, library) -> None:
    class WrongShape(HashEmbeddingProvider):
        def embed_documents(self, texts):
            return np.zeros((len(texts), 3), dtype=np.float32)

    with pytest.raises(IndexingError) as info:
        index_doc(make_search(core, WrongShape(256)), library.document_id, force=True)
    assert info.value.code == "embedding_failed"


def test_documents_without_text_index_cleanly_with_no_chunks(core, search) -> None:
    doc = ingest_pdf(core, [None, None])
    result = index_doc(search, doc.document_id)
    assert result.chunk_count == 0 and result.status == "indexed"
    assert core.vectors.count() == 0
    assert search.retriever.search("anything", DEMO_PRINCIPAL) == []


def test_hash_embedder_is_documented_as_non_semantic() -> None:
    from pathlib import Path

    readme = (Path(__file__).parents[2] / "README.md").read_text(encoding="utf-8")
    assert "not semantic" in readme.lower()


def test_retriever_uses_its_default_settings(core, search, library) -> None:
    retriever = HybridRetriever(core.index, core.vectors, search.embedder, top_k=1, min_score=0.0, rrf_k=10)
    assert len(retriever.search("within days terms policy warranty", DEMO_PRINCIPAL)) == 1
