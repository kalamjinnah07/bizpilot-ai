import hashlib
import re

import pytest
from conftest import build_pdf, upload
from fastapi.testclient import TestClient
from pdf_text import build_text_pdf

from app.api.routes import documents as documents_route
from app.main import app
from app.rag.ingestion.extractor import ExtractionError

PAGE_ONE = "Invoice policy overview.\nPayments are due within thirty days of the invoice date."
PAGE_THREE = "Refund requests\nmust be filed in writing within fourteen days."
MULTI = ["Page one " + PAGE_ONE, None, "Page three " + PAGE_THREE]


def upload_text_pdf(client, pages=None, filename="policy.pdf") -> dict:
    response = upload(client, build_text_pdf(pages or MULTI), filename)
    assert response.status_code == 201, response.text
    return response.json()


def stored_path(uploads_dir, body):
    return uploads_dir / f"{body['document_id']}.pdf"


def test_inspect_returns_pages_chunks_and_summary(api) -> None:
    client, _ = api
    body = upload_text_pdf(client)

    response = client.get(f"/api/v1/documents/{body['document_id']}/text")

    assert response.status_code == 200
    data = response.json()
    assert data["document"]["document_id"] == body["document_id"]
    assert data["document"]["filename"] == "policy.pdf"
    assert data["summary"] == {
        "pages_total": 3,
        "pages_with_text": 2,
        "pages_needing_ocr": 1,
        "pages_failed": 0,
        "chunk_count": len(data["chunks"]),
        "ocr_performed": False,
    }
    assert [p["page_number"] for p in data["pages"]] == [1, 2, 3]
    assert [p["status"] for p in data["pages"]] == ["ok", "needs_ocr", "ok"]
    assert data["pages"][1]["char_count"] == 0 and data["pages"][1]["chunk_count"] == 0
    assert {c["page_number"] for c in data["chunks"]} == {1, 3}
    assert data["chunk_size"] == 1000 and data["chunk_overlap"] == 150
    for chunk in data["chunks"]:
        assert chunk["document_id"] == body["document_id"]
        assert set(chunk) == {"document_id", "chunk_index", "page_number", "start_offset", "end_offset",
                              "char_count", "text"}


def test_text_is_omitted_by_default_and_included_on_request(api) -> None:
    client, _ = api
    doc_id = upload_text_pdf(client)["document_id"]

    plain = client.get(f"/api/v1/documents/{doc_id}/text").json()
    assert all(p["text"] is None for p in plain["pages"]) and all(c["text"] is None for c in plain["chunks"])

    full = client.get(f"/api/v1/documents/{doc_id}/text", params={"include_text": "true"}).json()
    assert full["pages"][0]["text"] == MULTI[0]
    assert full["pages"][1]["text"] == ""
    for chunk in full["chunks"]:
        page_text = full["pages"][chunk["page_number"] - 1]["text"]
        assert page_text[chunk["start_offset"] : chunk["end_offset"]] == chunk["text"]
        assert chunk["char_count"] == len(chunk["text"])


def test_page_filter_limits_pages_and_chunks_but_not_summary(api) -> None:
    client, _ = api
    doc_id = upload_text_pdf(client)["document_id"]

    data = client.get(f"/api/v1/documents/{doc_id}/text", params={"page": 3, "include_text": "true"}).json()

    assert [p["page_number"] for p in data["pages"]] == [3]
    assert {c["page_number"] for c in data["chunks"]} == {3}
    assert data["summary"]["pages_total"] == 3
    assert "Refund" in data["pages"][0]["text"]


def test_page_outside_the_document_is_404(api) -> None:
    client, _ = api
    doc_id = upload_text_pdf(client)["document_id"]
    response = client.get(f"/api/v1/documents/{doc_id}/text", params={"page": 9})
    assert response.status_code == 404 and response.json()["detail"]["code"] == "page_not_found"
    assert client.get(f"/api/v1/documents/{doc_id}/text", params={"page": 0}).status_code == 422


def test_scanned_style_document_reports_needs_ocr_and_no_chunks(api) -> None:
    client, _ = api
    doc_id = upload(client, build_pdf(pages=2)).json()["document_id"]

    data = client.get(f"/api/v1/documents/{doc_id}/text").json()

    assert data["summary"]["pages_needing_ocr"] == 2 and data["summary"]["chunk_count"] == 0
    assert data["chunks"] == []


def test_long_pages_are_split_with_overlap_inside_each_page(api, monkeypatch) -> None:
    client, _ = api
    words = " ".join(f"term{i:03d}" for i in range(60))
    doc_id = upload_text_pdf(client, [words, words.replace("term", "item")])["document_id"]
    monkeypatch.setattr(documents_route.settings, "rag_chunk_size", 100)
    monkeypatch.setattr(documents_route.settings, "rag_chunk_overlap", 20)

    data = client.get(f"/api/v1/documents/{doc_id}/text", params={"include_text": "true"}).json()

    assert (data["chunk_size"], data["chunk_overlap"]) == (100, 20)
    assert len(data["chunks"]) > 4
    assert [c["chunk_index"] for c in data["chunks"]] == list(range(len(data["chunks"])))
    for chunk in data["chunks"]:
        assert len(chunk["text"]) <= 100
        assert ("term" in chunk["text"]) != ("item" in chunk["text"])  # never mixes pages
    page_one = [c for c in data["chunks"] if c["page_number"] == 1]
    assert page_one[1]["start_offset"] < page_one[0]["end_offset"]  # overlap


def test_multilingual_document_round_trips(api) -> None:
    client, _ = api
    text = "नमस्ते दुनिया\n日本語のテキスト Привет café"
    doc_id = upload_text_pdf(client, [text])["document_id"]
    data = client.get(f"/api/v1/documents/{doc_id}/text", params={"include_text": "true"}).json()
    assert data["pages"][0]["text"] == text
    assert data["chunks"][0]["text"] == text


def test_original_pdf_is_never_modified(api, uploads_dir) -> None:
    client, _ = api
    body = upload_text_pdf(client)
    path = stored_path(uploads_dir, body)
    before, mtime = path.read_bytes(), path.stat().st_mtime_ns

    for _ in range(3):
        assert client.get(f"/api/v1/documents/{body['document_id']}/text").status_code == 200

    assert path.read_bytes() == before and path.stat().st_mtime_ns == mtime
    assert hashlib.sha256(before).hexdigest() == body["sha256"]
    assert sorted(p.name for p in uploads_dir.iterdir()) == [path.name]  # no temp or derived files


@pytest.mark.parametrize("document_id", ["0" * 32, "unknown", "../../etc/passwd", "a" * 500, "%2e%2e"])
def test_unknown_or_hostile_ids_are_404(api, document_id) -> None:
    client, _ = api
    response = client.get(f"/api/v1/documents/{document_id}/text")
    assert response.status_code in (404, 405)
    if response.status_code == 404 and response.headers["content-type"].startswith("application/json"):
        assert response.json()["detail"] in ({"code": "not_found", "message": "Document not found."}, "Not Found")


def test_missing_file_on_disk_is_a_safe_410(api, uploads_dir) -> None:
    client, _ = api
    body = upload_text_pdf(client)
    stored_path(uploads_dir, body).unlink()

    response = client.get(f"/api/v1/documents/{body['document_id']}/text")

    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "file_unavailable"
    assert str(uploads_dir) not in response.text and body["document_id"] + ".pdf" not in response.text


def test_file_changed_after_upload_is_rejected(api, uploads_dir) -> None:
    client, _ = api
    body = upload_text_pdf(client)
    path = stored_path(uploads_dir, body)
    path.write_bytes(path.read_bytes() + b"\n% tampered")

    response = client.get(f"/api/v1/documents/{body['document_id']}/text")

    assert response.status_code == 410 and response.json()["detail"]["code"] == "file_unavailable"


def test_unreadable_but_unchanged_file_is_a_safe_422(api, uploads_dir, repository) -> None:
    client, _ = api
    body = upload_text_pdf(client)
    path = stored_path(uploads_dir, body)
    garbage = b"%PDF-1.4\nnot really\n%%EOF"
    path.write_bytes(garbage)
    record = repository.get(body["document_id"])
    repository._by_id[record.document_id] = type(record)(**{**record.__dict__, "sha256": hashlib.sha256(garbage).hexdigest()})

    response = client.get(f"/api/v1/documents/{body['document_id']}/text")

    assert response.status_code == 422
    assert response.json()["detail"] == {"code": "extraction_failed", "message": "The document text could not be extracted."}
    assert "pypdf" not in response.text.lower() and str(uploads_dir) not in response.text


def test_unexpected_extractor_errors_do_not_leak(api, monkeypatch) -> None:
    client, _ = api
    body = upload_text_pdf(client)

    def explode(self, path):
        raise RuntimeError(f"secret internals at {path}")

    monkeypatch.setattr(documents_route.PypdfExtractor, "extract_pages", explode)

    response = client.get(f"/api/v1/documents/{body['document_id']}/text")

    assert response.status_code == 422
    assert "secret internals" not in response.text and "uploads" not in response.text


def test_extraction_error_from_extractor_maps_to_422(api, monkeypatch) -> None:
    client, _ = api
    body = upload_text_pdf(client)

    def fail(self, path):
        raise ExtractionError("unreadable")

    monkeypatch.setattr(documents_route.PypdfExtractor, "extract_pages", fail)
    assert client.get(f"/api/v1/documents/{body['document_id']}/text").status_code == 422


def test_responses_never_expose_filesystem_paths(api, uploads_dir) -> None:
    client, _ = api
    body = upload_text_pdf(client)
    text = client.get(f"/api/v1/documents/{body['document_id']}/text", params={"include_text": "true"}).text
    assert str(uploads_dir) not in text and "storage_name" not in text
    assert not re.search(r"[A-Za-z]:[/\\\\]|/tmp/|\.pdf\b.*uploads", text.replace("policy.pdf", ""))


def test_other_owner_cannot_inspect_a_document(api, repository) -> None:
    client, _ = api
    body = upload_text_pdf(client)
    record = repository.get(body["document_id"])
    repository._by_id[record.document_id] = type(record)(**{**record.__dict__, "owner_id": "someone-else"})

    response = client.get(f"/api/v1/documents/{body['document_id']}/text")

    assert response.status_code == 404  # same answer as for a missing document


def test_existing_upload_behaviour_is_unchanged(api) -> None:
    client, _ = api
    assert upload(client, build_pdf(), "x.pdf").status_code == 201
    assert upload(client, b"nope", "x.pdf").status_code == 415


def test_get_on_collection_route_still_not_allowed() -> None:
    assert TestClient(app).get("/api/v1/documents").status_code == 405
