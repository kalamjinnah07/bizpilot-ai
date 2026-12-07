import pytest
from conftest import upload
from fastapi.testclient import TestClient
from pdf_text import build_text_pdf

from app.api import deps
from app.core.settings import settings
from app.main import app
from app.rag.embeddings import fastembed_provider

PAGES = [
    "Refund policy: customers may request a refund within fourteen days of purchase.",
    "Shipping terms: parcels are delivered within five business days.",
]


def upload_doc(client, pages=None, name="handbook.pdf") -> dict:
    response = upload(client, build_text_pdf(pages or PAGES), name)
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_index_search_flow_returns_sources(rag_client) -> None:
    doc = upload_doc(rag_client)

    indexed = rag_client.post(f"/api/v1/documents/{doc['document_id']}/index")
    assert indexed.status_code == 200
    assert indexed.json() == {
        "document_id": doc["document_id"], "status": "indexed", "page_count": 2,
        "chunk_count": 2, "embedding_model": "hash-v1-256", "embedding_dimension": 256,
    }

    response = rag_client.post("/api/v1/rag/search", json={"query": "refund within fourteen days"})

    assert response.status_code == 200
    body = response.json()
    assert body["embedding_model"] == "hash-v1-256" and body["query"] == "refund within fourteen days"
    top = body["results"][0]
    assert top["document_id"] == doc["document_id"] and top["document_name"] == "handbook.pdf"
    assert top["page_number"] == 1 and "refund" in top["text"].lower()
    assert set(top) == {"document_id", "document_name", "page_number", "chunk_index", "start_offset", "end_offset",
                        "text", "score", "vector_score", "keyword_score", "vector_rank", "keyword_rank"}
    assert "answer" not in body  # retrieval only: no generated answer


def test_indexing_is_idempotent_through_the_api(rag_client, core) -> None:
    doc = upload_doc(rag_client)
    url = f"/api/v1/documents/{doc['document_id']}/index"
    assert rag_client.post(url).json()["status"] == "indexed"
    counts = core.index.counts()
    assert rag_client.post(url).json()["status"] == "already_indexed"
    assert rag_client.post(url, params={"force": "true"}).json()["status"] == "indexed"
    assert core.index.counts() == counts


def test_unindexed_documents_are_not_searchable(rag_client) -> None:
    upload_doc(rag_client)
    assert rag_client.post("/api/v1/rag/search", json={"query": "refund"}).json()["results"] == []


def test_search_on_an_empty_index(rag_client) -> None:
    response = rag_client.post("/api/v1/rag/search", json={"query": "anything"})
    assert response.status_code == 200 and response.json()["results"] == []


def test_delete_removes_document_from_search_text_and_disk(rag_client, core) -> None:
    doc = upload_doc(rag_client)
    rag_client.post(f"/api/v1/documents/{doc['document_id']}/index")
    assert rag_client.post("/api/v1/rag/search", json={"query": "refund"}).json()["results"]

    assert rag_client.delete(f"/api/v1/documents/{doc['document_id']}").status_code == 204

    assert rag_client.post("/api/v1/rag/search", json={"query": "refund"}).json()["results"] == []
    assert rag_client.get(f"/api/v1/documents/{doc['document_id']}/text").status_code == 404
    assert rag_client.delete(f"/api/v1/documents/{doc['document_id']}").status_code == 404
    assert list(core.storage.uploads_dir.iterdir()) == []
    assert core.index.counts() == {"documents": 0, "pages": 0, "chunks": 0, "chunk_vectors": 0}
    # the same file can be uploaded again after deletion
    assert upload(rag_client, build_text_pdf(PAGES), "again.pdf").status_code == 201


@pytest.mark.parametrize("document_id", ["0" * 32, "unknown", "a" * 300])
def test_unknown_documents_are_404_for_index_and_delete(rag_client, document_id) -> None:
    for response in (rag_client.post(f"/api/v1/documents/{document_id}/index"), rag_client.delete(f"/api/v1/documents/{document_id}")):
        assert response.status_code == 404
        assert response.json()["detail"] == {"code": "not_found", "message": "Document not found."}


def test_missing_file_is_reported_safely_when_indexing(rag_client, core) -> None:
    doc = upload_doc(rag_client)
    (core.storage.uploads_dir / f"{doc['document_id']}.pdf").unlink()
    response = rag_client.post(f"/api/v1/documents/{doc['document_id']}/index")
    assert response.status_code == 410 and response.json()["detail"]["code"] == "file_unavailable"
    assert str(core.storage.uploads_dir) not in response.text


@pytest.mark.parametrize(
    "payload",
    [{}, {"query": ""}, {"query": "x" * 501}, {"query": "ok", "top_k": 0}, {"query": "ok", "top_k": 51},
     {"query": "ok", "min_score": 1.5}, {"query": "ok", "min_score": -0.1}, {"query": "ok", "sql": "DROP TABLE x"}],
)
def test_search_requests_are_validated(rag_client, payload) -> None:
    assert rag_client.post("/api/v1/rag/search", json=payload).status_code == 422


def test_search_respects_top_k_and_min_score(rag_client) -> None:
    doc = upload_doc(rag_client)
    rag_client.post(f"/api/v1/documents/{doc['document_id']}/index")
    one = rag_client.post("/api/v1/rag/search", json={"query": "days purchase delivered", "top_k": 1}).json()
    assert len(one["results"]) == 1 and one["top_k"] == 1
    strict = rag_client.post("/api/v1/rag/search", json={"query": "days", "min_score": 1.0}).json()
    assert strict["min_score"] == 1.0
    assert all(r["vector_score"] is None for r in strict["results"])


def test_model_mismatch_is_a_safe_409(rag_client, core, search) -> None:
    doc = upload_doc(rag_client)
    rag_client.post(f"/api/v1/documents/{doc['document_id']}/index")
    from conftest import make_search
    from app.rag.embeddings.hash_provider import HashEmbeddingProvider

    other = make_search(core, HashEmbeddingProvider(64))
    app.dependency_overrides[deps.get_search_runtime] = lambda: other
    response = rag_client.post("/api/v1/rag/search", json={"query": "refund"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "embedding_model_mismatch"
    assert "hash-v1" not in response.text


def test_unavailable_embedding_provider_gives_safe_503_and_uploads_still_work(core, monkeypatch) -> None:
    app.dependency_overrides[deps.get_core_runtime] = lambda: core
    monkeypatch.setattr(deps, "get_core_runtime", lambda: core)
    monkeypatch.setattr(settings, "rag_embedding_provider", "fastembed")
    monkeypatch.setattr(fastembed_provider, "_probe_result", "the onnxruntime package is missing or failed to load (exit code 139)")
    deps._cached_search_runtime.cache_clear()
    client = TestClient(app)
    try:
        doc = upload_doc(client)  # ingestion has no embedding dependency
        for response in (
            client.post(f"/api/v1/documents/{doc['document_id']}/index"),
            client.post("/api/v1/rag/search", json={"query": "refund"}),
            client.delete(f"/api/v1/documents/{doc['document_id']}"),
        ):
            assert response.status_code == 503
            assert response.json()["detail"] == {"code": "embedding_unavailable", "message": "The embedding provider is not available."}
            assert "onnx" not in response.text and "139" not in response.text
        assert client.get(f"/api/v1/documents/{doc['document_id']}/text").status_code == 200
    finally:
        app.dependency_overrides.clear()
        deps._cached_search_runtime.cache_clear()


def test_responses_never_contain_paths_or_secrets(rag_client, core) -> None:
    doc = upload_doc(rag_client)
    texts = [
        rag_client.post(f"/api/v1/documents/{doc['document_id']}/index").text,
        rag_client.post("/api/v1/rag/search", json={"query": "refund"}).text,
    ]
    for text in texts:
        assert str(core.data_dir) not in text and "sqlite" not in text.lower() and "storage_name" not in text
