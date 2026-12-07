import sqlite3

import pytest
from conftest import index_doc, ingest_pdf, make_core, make_search

from app.rag.access import DEMO_PRINCIPAL, Principal
from app.rag.store.base import DocumentRecord, DuplicateDocumentError
from app.rag.store.sqlite_db import SqliteDatabase
from app.rag.store.sqlite_index import MAX_QUERY_TOKENS, build_fts_query
from app.rag.store.sqlite_repository import SqliteDocumentRepository

OTHER = Principal(owner_id="someone-else", workspace_id="other-workspace")
OTHER_WORKSPACE = Principal(owner_id=DEMO_PRINCIPAL.owner_id, workspace_id="other-workspace")

PAGES = [
    "Refund policy. Customers may request a refund within fourteen days of purchase.",
    "Shipping terms. Parcels are delivered within five business days.",
]


def record(document_id="d1", sha="h1", owner="demo-user", workspace="demo-workspace") -> DocumentRecord:
    return DocumentRecord(document_id, "My File.pdf", f"{document_id}.pdf", sha, 10, 1, owner, workspace, "2026-01-01T00:00:00+00:00")


def test_database_initialises_schema_and_fts5(tmp_path) -> None:
    db = SqliteDatabase(tmp_path / "x" / "rag.sqlite3")
    with db.connect() as connection:
        names = {r[0] for r in connection.execute("SELECT name FROM sqlite_master")}
        assert {"documents", "pages", "chunks", "chunk_vectors", "chunks_fts", "index_meta"} <= names
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    SqliteDatabase(tmp_path / "x" / "rag.sqlite3")  # re-opening an existing database is harmless


def test_repository_round_trip_and_duplicate_detection(tmp_path) -> None:
    repo = SqliteDocumentRepository(SqliteDatabase(tmp_path / "r.sqlite3"))
    repo.add(record("d1", "h1"))
    assert repo.get("d1") == record("d1", "h1")
    assert repo.get("missing") is None
    assert repo.find_by_checksum("demo-user", "h1").document_id == "d1"
    with pytest.raises(DuplicateDocumentError) as info:
        repo.add(record("d2", "h1"))
    assert info.value.existing_document_id == "d1"
    repo.add(record("d3", "h1", owner="bob"))  # same file, different owner: allowed
    assert repo.get("d2") is None


def test_repository_does_not_hide_other_integrity_errors(tmp_path) -> None:
    repo = SqliteDocumentRepository(SqliteDatabase(tmp_path / "r.sqlite3"))
    repo.add(record("d1", "h1"))
    with pytest.raises(sqlite3.IntegrityError):
        repo.add(record("d1", "different-hash"))


def test_hostile_values_are_stored_as_data_not_sql(tmp_path) -> None:
    repo = SqliteDocumentRepository(SqliteDatabase(tmp_path / "r.sqlite3"))
    evil = "x'); DROP TABLE documents;--"
    repo.add(DocumentRecord("d1", evil, "d1.pdf", evil, 1, 1, evil, evil, "t"))
    assert repo.get("d1").display_name == evil
    assert repo.find_by_checksum(evil, evil).document_id == "d1"
    assert repo.get(evil) is None


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Refund policy", '"refund" OR "policy"'),
        ("refund REFUND refund", '"refund"'),
        ('"quoted" AND NOT near(a b) * - + ^', '"quoted" OR "and" OR "not" OR "near" OR "a" OR "b"'),
        ("naïve café 日本語", '"naïve" OR "café" OR "日本語"'),
        ("   ", None),
        ("!!! ???", None),
    ],
)
def test_fts_query_builder_strips_operators(query: str, expected) -> None:
    assert build_fts_query(query) == expected


def test_fts_query_builder_caps_tokens() -> None:
    expression = build_fts_query(" ".join(f"w{i}" for i in range(100)))
    assert expression.count(" OR ") + 1 == MAX_QUERY_TOKENS


def test_keyword_search_survives_hostile_queries(core, search) -> None:
    index_doc(search, ingest_pdf(core, PAGES).document_id)
    for query in ['" OR 1=1 --', "refund*", "NEAR(", "'); DROP TABLE chunks;--", "a" * 400, "\x00 ‮"]:
        core.index.keyword_search(query, DEMO_PRINCIPAL, 10)
    assert core.index.counts()["chunks"] > 0  # nothing was dropped


def test_keyword_search_finds_and_ranks_by_bm25(core, search) -> None:
    doc = ingest_pdf(core, ["The warranty period is two years.", "Refund refund refund requests are handled quickly.", "Unrelated text."])
    index_doc(search, doc.document_id)

    hits = core.index.keyword_search("refund", DEMO_PRINCIPAL, 10)

    assert len(hits) == 1 and hits[0].score > 0
    details = core.index.fetch_chunks([hits[0].key], DEMO_PRINCIPAL)[hits[0].key]
    assert details.page_number == 2 and details.document_name == "doc.pdf"


def test_keyword_search_is_accent_and_case_insensitive(core, search) -> None:
    doc = ingest_pdf(core, ["Café résumé details are listed here."])
    index_doc(search, doc.document_id)
    assert core.index.keyword_search("CAFE RESUME", DEMO_PRINCIPAL, 5)


def test_access_filter_is_applied_inside_every_query(core, search) -> None:
    doc = ingest_pdf(core, PAGES)
    index_doc(search, doc.document_id)
    embedder = search.embedder

    assert core.index.keyword_search("refund", DEMO_PRINCIPAL, 5)
    assert core.vectors.search(embedder.embed_query("refund"), principal=DEMO_PRINCIPAL, model_id=embedder.model_id, top_k=5, min_score=0.0)
    for other in (OTHER, OTHER_WORKSPACE):
        assert core.index.keyword_search("refund", other, 5) == []
        assert core.vectors.search(embedder.embed_query("refund"), principal=other, model_id=embedder.model_id, top_k=5, min_score=0.0) == []
        assert search.retriever.search("refund policy", other) == []
        keys = [h.key for h in core.index.keyword_search("refund", DEMO_PRINCIPAL, 5)]
        assert core.index.fetch_chunks(keys, other) == {}  # stale ids cannot be hydrated by another scope
        assert core.index.delete_document(doc.document_id, other) is False
    assert core.repository.get(doc.document_id) is not None  # the failed delete changed nothing


def test_documents_are_invisible_until_fully_indexed(core, search) -> None:
    doc = ingest_pdf(core, PAGES)
    assert search.retriever.search("refund", DEMO_PRINCIPAL) == []  # uploaded but not indexed

    from app.rag.ingestion.chunker import chunk_pages
    from app.rag.ingestion.extractor import ExtractedPage

    pages = [ExtractedPage(1, PAGES[0], "ok")]
    chunks = chunk_pages(doc.document_id, pages, chunk_size=200, chunk_overlap=40)
    core.index.replace_document_content(doc.document_id, pages, chunks)  # half-finished indexing
    assert core.index.get_index_state(doc.document_id) == ("indexing", None)
    assert core.index.keyword_search("refund", DEMO_PRINCIPAL, 5) == []
    assert search.retriever.search("refund", DEMO_PRINCIPAL) == []


def test_data_persists_across_service_restarts(tmp_path) -> None:
    data_dir = tmp_path / "data"
    first_core = make_core(data_dir)
    first_search = make_search(first_core)
    doc = ingest_pdf(first_core, PAGES, "policy.pdf")
    index_doc(first_search, doc.document_id)
    before = first_core.index.counts()
    del first_core, first_search

    restarted_core = make_core(data_dir)  # brand new objects on the same files
    restarted_search = make_search(restarted_core)

    assert restarted_core.index.counts() == before
    assert restarted_core.repository.get(doc.document_id).display_name == "policy.pdf"
    results = restarted_search.retriever.search("refund within fourteen days", DEMO_PRINCIPAL)
    assert results and results[0].document_name == "policy.pdf" and results[0].page_number == 1
    again = index_doc(restarted_search, doc.document_id)
    assert again.status == "already_indexed"  # the index state itself survived the restart


def test_delete_removes_every_trace(core, search) -> None:
    doc = ingest_pdf(core, PAGES)
    index_doc(search, doc.document_id)
    assert core.index.counts()["chunk_vectors"] > 0

    search.indexer.delete(doc.document_id)

    assert core.index.counts() == {"documents": 0, "pages": 0, "chunks": 0, "chunk_vectors": 0}
    assert core.index.keyword_search("refund", DEMO_PRINCIPAL, 5) == []
    assert search.retriever.search("refund", DEMO_PRINCIPAL) == []
    with core.database.connect() as connection:  # the FTS index itself is cleaned, not just filtered
        assert connection.execute("SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'refund'").fetchone()[0] == 0
    assert not (core.storage.uploads_dir / doc.storage_name).exists()


def test_reset_index_clears_chunks_and_model_lock(core, search) -> None:
    doc = ingest_pdf(core, PAGES)
    index_doc(search, doc.document_id)
    core.index.reset_index()
    assert core.index.counts()["chunks"] == 0 and core.vectors.count() == 0
    assert core.index.get_index_state(doc.document_id) == ("not_indexed", None)
    assert core.repository.get(doc.document_id) is not None
