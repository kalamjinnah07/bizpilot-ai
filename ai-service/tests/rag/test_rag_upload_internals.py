import asyncio
import io
import os

import pytest
from conftest import build_pdf, stored_files

from app.rag.access import DEMO_PRINCIPAL
from app.rag.ingestion.errors import DocumentRejected
from app.rag.ingestion.filenames import has_pdf_extension, sanitize_display_name
from app.rag.ingestion.storage import CHUNK_SIZE, UploadStorage
from app.rag.store.base import DocumentRecord, DuplicateDocumentError
from app.rag.store.memory import InMemoryDocumentRepository


def reader_for(data: bytes, calls: list[int] | None = None):
    stream = io.BytesIO(data)

    async def read(n: int) -> bytes:
        chunk = stream.read(n)
        if calls is not None:
            calls.append(len(chunk))
        return chunk

    return read


def run(coro):
    return asyncio.run(coro)


def test_sanitize_display_name_examples() -> None:
    assert sanitize_display_name("../../etc/passwd.pdf") == "passwd.pdf"
    bs = chr(92)
    assert sanitize_display_name(f"C:{bs}x{bs}Budget 2026.PDF") == "Budget 2026.pdf"
    assert sanitize_display_name(None) == "document.pdf"
    assert sanitize_display_name("..pdf") == "pdf.pdf"
    assert sanitize_display_name("\u202e...") == "document.pdf"
    assert sanitize_display_name("a.b.c.pdf") == "a.b.c.pdf"


def test_has_pdf_extension() -> None:
    assert has_pdf_extension("x.PDF")
    assert not has_pdf_extension("x.pdf.exe") and not has_pdf_extension(None) and not has_pdf_extension("")


def test_stream_is_read_in_bounded_chunks_and_stops_at_limit(uploads_dir) -> None:
    storage = UploadStorage(uploads_dir)
    calls: list[int] = []
    data = b"%PDF-1.4\n" + b"A" * (CHUNK_SIZE * 10)

    with pytest.raises(DocumentRejected) as info:
        run(storage.stage(reader_for(data, calls), max_bytes=CHUNK_SIZE * 2))

    assert info.value.code == "too_large"
    assert max(calls) <= CHUNK_SIZE
    assert len(calls) <= 4  # stopped early instead of reading the whole stream
    assert stored_files(uploads_dir) == []


def test_non_pdf_is_rejected_on_first_chunk_without_reading_more(uploads_dir) -> None:
    storage = UploadStorage(uploads_dir)
    calls: list[int] = []
    with pytest.raises(DocumentRejected):
        run(storage.stage(reader_for(b"GIF89a" + b"x" * CHUNK_SIZE * 5, calls), max_bytes=10**7))
    assert len(calls) == 1
    assert stored_files(uploads_dir) == []


def test_storage_names_are_server_generated(uploads_dir) -> None:
    storage = UploadStorage(uploads_dir)
    staged = run(storage.stage(reader_for(build_pdf()), 10**7))
    assert staged.final_path.parent == storage.uploads_dir
    assert staged.final_path.name == f"{staged.document_id}.pdf"
    storage.discard(staged.temp_path)


def test_cleanup_when_repository_fails(make_service, uploads_dir, repository, monkeypatch) -> None:
    def boom(record: DocumentRecord) -> None:
        raise RuntimeError("db down")

    monkeypatch.setattr(repository, "add", boom)
    with pytest.raises(RuntimeError):
        run(make_service().ingest("a.pdf", reader_for(build_pdf())))
    assert stored_files(uploads_dir) == []


def test_cleanup_when_commit_fails(make_service, uploads_dir, monkeypatch) -> None:
    def boom(*_args, **_kwargs) -> None:
        raise OSError("disk error")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        run(make_service().ingest("a.pdf", reader_for(build_pdf())))
    assert stored_files(uploads_dir) == []


def test_cleanup_when_stream_breaks_midway(make_service, uploads_dir) -> None:
    pdf = build_pdf()
    sent = {"done": False}

    async def read(n: int) -> bytes:
        if not sent["done"]:
            sent["done"] = True
            return pdf[:50]
        raise ConnectionResetError("client went away")

    with pytest.raises(ConnectionResetError):
        run(make_service().ingest("a.pdf", read))
    assert stored_files(uploads_dir) == []


def test_cleanup_when_cancelled(make_service, uploads_dir) -> None:
    async def read(n: int) -> bytes:
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        run(make_service().ingest("a.pdf", read))
    assert stored_files(uploads_dir) == []


def test_duplicate_is_resolved_by_repository_and_file_removed(make_service, uploads_dir) -> None:
    pdf = build_pdf()
    service = make_service()
    first = run(service.ingest("a.pdf", reader_for(pdf)))
    with pytest.raises(DocumentRejected) as info:
        run(service.ingest("b.pdf", reader_for(pdf)))
    assert info.value.code == "duplicate" and info.value.existing_document_id == first.document_id
    assert stored_files(uploads_dir) == [first.storage_name]


def test_repository_is_per_owner() -> None:
    repo = InMemoryDocumentRepository()
    base = dict(display_name="a.pdf", storage_name="x.pdf", sha256="h", size_bytes=1, page_count=1,
                workspace_id="w", created_at="t")
    repo.add(DocumentRecord(document_id="1", owner_id="alice", **base))
    repo.add(DocumentRecord(document_id="2", owner_id="bob", **base))
    with pytest.raises(DuplicateDocumentError):
        repo.add(DocumentRecord(document_id="3", owner_id="alice", **base))
    assert repo.find_by_checksum("bob", "h").document_id == "2"
    assert repo.get("missing") is None


def test_demo_identity_is_documented_as_prototype() -> None:
    import app.rag.access as access

    assert DEMO_PRINCIPAL.owner_id == "demo-user"
    assert "NO per-user isolation" in open(access.__file__, encoding="utf-8").read()


def test_uploaded_content_is_never_executed_or_rendered() -> None:
    import pathlib

    banned = ("subprocess", "os.system", "eval(", "exec(", "pdftoppm", "fitz", "render_page")
    for path in (pathlib.Path(__file__).parents[2] / "app" / "rag" / "ingestion").glob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert not any(word in source for word in banned), path
        if path.name != "extractor.py":  # since Phase 3.2 only the extractor may read page text
            assert "extract_text" not in source, path
