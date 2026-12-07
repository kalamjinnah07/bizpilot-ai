import hashlib
import re

import pytest
from conftest import build_pdf, stored_files, upload

UUID_HEX = re.compile(r"^[0-9a-f]{32}$")


def test_valid_pdf_is_stored_with_uuid_name(api, uploads_dir, repository) -> None:
    client, _ = api
    pdf = build_pdf(pages=3)

    response = upload(client, pdf, "Q3 Report.PDF")

    assert response.status_code == 201
    body = response.json()
    assert UUID_HEX.match(body["document_id"])
    assert body["filename"] == "Q3 Report.pdf"
    assert body["page_count"] == 3
    assert body["size_bytes"] == len(pdf)
    assert body["sha256"] == hashlib.sha256(pdf).hexdigest()
    assert body["status"] == "uploaded"
    assert set(body) == {"document_id", "filename", "size_bytes", "page_count", "sha256",
                         "status", "workspace_id", "created_at"}
    assert stored_files(uploads_dir) == [f"{body['document_id']}.pdf"]
    assert (uploads_dir / f"{body['document_id']}.pdf").read_bytes() == pdf
    record = repository.get(body["document_id"])
    assert record is not None and record.owner_id == "demo-user"


def test_content_type_is_not_trusted(api) -> None:
    client, _ = api
    assert upload(client, build_pdf(), content_type="text/plain").status_code == 201
    assert upload(client, build_pdf(pages=2), content_type="application/octet-stream").status_code == 201


def test_wrong_magic_bytes_rejected_even_with_pdf_name_and_type(api, uploads_dir) -> None:
    client, _ = api
    response = upload(client, b"MZ\x90\x00 this is an executable", "invoice.pdf", "application/pdf")
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "unsupported_type"
    assert stored_files(uploads_dir) == []


@pytest.mark.parametrize("filename", ["notes.txt", "archive.pdf.exe", "pdf", "report.pdf.zip"])
def test_non_pdf_extension_rejected_even_with_valid_pdf_bytes(api, uploads_dir, filename) -> None:
    client, _ = api
    response = upload(client, build_pdf(), filename)
    assert response.status_code == 415
    assert stored_files(uploads_dir) == []


def test_short_non_pdf_body_rejected(api, uploads_dir) -> None:
    client, _ = api
    assert upload(client, b"%P", "a.pdf").status_code == 415
    assert stored_files(uploads_dir) == []


def test_empty_file_rejected(api, uploads_dir) -> None:
    client, _ = api
    response = upload(client, b"", "empty.pdf")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "empty_file"
    assert stored_files(uploads_dir) == []


def test_oversized_file_rejected_and_partial_file_removed(api, uploads_dir) -> None:
    client, set_limits = api
    pdf = build_pdf(pages=2)
    set_limits(max_bytes=len(pdf) - 1)

    response = upload(client, pdf)

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "too_large"
    assert stored_files(uploads_dir) == []


def test_file_exactly_at_limit_is_accepted(api) -> None:
    client, set_limits = api
    pdf = build_pdf()
    set_limits(max_bytes=len(pdf))
    assert upload(client, pdf).status_code == 201


def test_encrypted_pdf_rejected(api, uploads_dir) -> None:
    client, _ = api
    response = upload(client, build_pdf(encrypt="secret"))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "encrypted_pdf"
    assert stored_files(uploads_dir) == []


@pytest.mark.parametrize(
    "content",
    [
        b"%PDF-1.4\nthis is not really a pdf\n%%EOF",
        b"%PDF-1.7\n" + b"\x00\x01\x02" * 200,
        build_pdf(pages=3)[:400],
    ],
    ids=["garbage-body", "binary-noise-no-eof", "truncated"],
)
def test_malformed_pdf_rejected(api, uploads_dir, content) -> None:
    client, _ = api
    response = upload(client, content)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "malformed_pdf"
    assert stored_files(uploads_dir) == []


def test_page_limit_enforced(api, uploads_dir) -> None:
    client, set_limits = api
    set_limits(max_pages=2)
    assert upload(client, build_pdf(pages=2)).status_code == 201
    response = upload(client, build_pdf(pages=3))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "too_many_pages"
    assert len(stored_files(uploads_dir)) == 1


def test_default_page_limit_is_200(api) -> None:
    client, _ = api
    assert upload(client, build_pdf(pages=200)).status_code == 201
    assert upload(client, build_pdf(pages=201)).json()["detail"]["code"] == "too_many_pages"


@pytest.mark.parametrize("flags", [{"js": True}, {"attachment": True}, {"open_action_js": True}])
def test_active_or_embedded_content_rejected(api, uploads_dir, flags) -> None:
    client, _ = api
    response = upload(client, build_pdf(**flags))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "unsupported_pdf"
    assert stored_files(uploads_dir) == []


def test_duplicate_checksum_rejected_and_not_stored_twice(api, uploads_dir) -> None:
    client, _ = api
    pdf = build_pdf(pages=2)
    first = upload(client, pdf, "a.pdf")
    second = upload(client, pdf, "different-name.pdf")

    assert first.status_code == 201
    assert second.status_code == 409
    detail = second.json()["detail"]
    assert detail["code"] == "duplicate"
    assert detail["existing_document_id"] == first.json()["document_id"]
    assert stored_files(uploads_dir) == [f"{first.json()['document_id']}.pdf"]


@pytest.mark.parametrize(
    "filename",
    [
        "../../etc/passwd.pdf",
        "..\\..\\windows\\system32\\evil.pdf",
        "/absolute/path/x.pdf",
        "C:\\temp\\x.pdf",
        "report\u202egpj.pdf",
        "na\x00me.pdf",
        "con<>:\"|?*.pdf",
        "....pdf",
        ".pdf",
        "a" * 500 + ".pdf",
    ],
)
def test_hostile_filenames_never_reach_the_filesystem(api, uploads_dir, filename) -> None:
    client, _ = api
    response = upload(client, build_pdf(), filename)

    assert response.status_code == 201
    body = response.json()
    assert re.fullmatch(r"[\w .()\-]+\.pdf", body["filename"])
    assert ".." not in body["filename"] and len(body["filename"]) <= 100
    assert stored_files(uploads_dir) == [f"{body['document_id']}.pdf"]
    assert not any(p.name.startswith("..") for p in uploads_dir.parent.iterdir())


def test_missing_file_field_is_a_validation_error(api) -> None:
    client, _ = api
    assert client.post("/api/v1/documents", data={"x": "y"}).status_code == 422


def test_error_responses_do_not_leak_paths_or_internals(api, uploads_dir) -> None:
    client, _ = api
    text = upload(client, b"%PDF-1.4\ngarbage\n%%EOF", "secret-name.pdf").text
    assert str(uploads_dir) not in text
    assert "secret-name" not in text
    assert "Traceback" not in text and "pypdf" not in text.lower()


def test_uploads_live_outside_static_directories(uploads_dir) -> None:
    from app.main import app

    assert not any(getattr(route, "path", "").startswith("/static") for route in app.routes)
    assert uploads_dir.name == "uploads"
