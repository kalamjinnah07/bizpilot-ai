import hashlib

import pytest
from conftest import build_pdf
from pdf_text import build_text_pdf

from app.rag.ingestion import extractor as extractor_module
from app.rag.ingestion.extractor import (
    ExtractedPage,
    ExtractionError,
    PdfExtractor,
    PypdfExtractor,
    has_usable_text,
    normalize_text,
)


def write(tmp_path, data: bytes):
    path = tmp_path / "doc.pdf"
    path.write_bytes(data)
    return path


def test_pypdf_extractor_satisfies_interface() -> None:
    assert isinstance(PypdfExtractor(), PdfExtractor)


def test_each_page_is_extracted_separately_with_one_based_numbers(tmp_path) -> None:
    path = write(tmp_path, build_text_pdf(["First page text", "Second page text", "Third page text"]))

    pages = PypdfExtractor().extract_pages(path)

    assert [p.page_number for p in pages] == [1, 2, 3]
    assert [p.text for p in pages] == ["First page text", "Second page text", "Third page text"]
    assert all(p.status == "ok" for p in pages)


def test_pages_without_text_are_marked_needs_ocr(tmp_path) -> None:
    path = write(tmp_path, build_text_pdf(["Real content on page one", None, "Content again on page three"]))

    pages = PypdfExtractor().extract_pages(path)

    assert [p.status for p in pages] == ["ok", "needs_ocr", "ok"]
    assert pages[1] == ExtractedPage(2, "", "needs_ocr")
    assert pages[2].page_number == 3  # numbering is not shifted by the empty page


def test_blank_pypdf_pages_are_needs_ocr(tmp_path) -> None:
    pages = PypdfExtractor().extract_pages(write(tmp_path, build_pdf(pages=2)))
    assert [p.status for p in pages] == ["needs_ocr", "needs_ocr"]


def test_unicode_and_multilingual_text_is_preserved(tmp_path) -> None:
    text = "नमस्ते दुनिया\n日本語のテキスト Привет café"
    pages = PypdfExtractor().extract_pages(write(tmp_path, build_text_pdf([text])))
    assert pages[0].text == text and pages[0].status == "ok"


def test_extraction_does_not_modify_the_pdf(tmp_path) -> None:
    path = write(tmp_path, build_text_pdf(["Some text to read", None]))
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    mtime = path.stat().st_mtime_ns

    PypdfExtractor().extract_pages(path)

    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert path.stat().st_mtime_ns == mtime


@pytest.mark.parametrize("data", [b"not a pdf at all", b"%PDF-1.4\ngarbage\n%%EOF", b""])
def test_unreadable_file_raises_extraction_error(tmp_path, data) -> None:
    with pytest.raises(ExtractionError):
        PypdfExtractor().extract_pages(write(tmp_path, data))


def test_encrypted_pdf_raises_extraction_error(tmp_path) -> None:
    with pytest.raises(ExtractionError):
        PypdfExtractor().extract_pages(write(tmp_path, build_pdf(encrypt="pw")))


def test_single_page_failure_is_isolated(tmp_path, monkeypatch) -> None:
    path = write(tmp_path, build_text_pdf(["Alpha beta gamma", "Delta epsilon zeta"]))
    from pypdf import PageObject

    original = PageObject.extract_text
    calls = {"n": 0}

    def flaky(self, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom with /secret/path")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(PageObject, "extract_text", flaky)

    pages = PypdfExtractor().extract_pages(path)

    assert [p.status for p in pages] == ["error", "ok"]
    assert pages[0].text == ""


def test_size_caps_raise_extraction_error(tmp_path, monkeypatch) -> None:
    path = write(tmp_path, build_text_pdf(["A reasonably long line of words", "Another page of words"]))
    monkeypatch.setattr(extractor_module, "MAX_PAGE_CHARS", 5)
    with pytest.raises(ExtractionError):
        PypdfExtractor().extract_pages(path)
    monkeypatch.setattr(extractor_module, "MAX_PAGE_CHARS", 500_000)
    monkeypatch.setattr(extractor_module, "MAX_TOTAL_CHARS", 30)
    with pytest.raises(ExtractionError):
        PypdfExtractor().extract_pages(path)


# ---- normalisation -------------------------------------------------------------------------


def test_normalize_collapses_spaces_but_keeps_line_breaks() -> None:
    assert normalize_text("  Hello \t  world  \nsecond  line  ") == "Hello world\nsecond line"


def test_normalize_keeps_paragraph_breaks_and_collapses_runs() -> None:
    assert normalize_text("Para one.\n\n\n\n\nPara two.\n   \nPara three.") == "Para one.\n\nPara two.\n\nPara three."


def test_normalize_handles_all_line_ending_styles() -> None:
    assert normalize_text("a\r\nb\rc\x0cd e") == "a\nb\nc\nd\ne"


def test_normalize_removes_control_chars_and_invisibles() -> None:
    assert normalize_text("co\x00ntrol­​﻿ text\x07") == "control text"


def test_normalize_preserves_joiners_and_applies_nfc() -> None:
    assert normalize_text("é") == "é"  # decomposed e + acute -> precomposed
    assert normalize_text("क्‍ष") == "क्‍ष"  # ZWJ kept


def test_normalize_does_not_alter_compatibility_characters() -> None:
    assert normalize_text("m² ﬁnal") == "m² ﬁnal"


@pytest.mark.parametrize(
    ("text", "usable"),
    [("", False), ("  \n ", False), ("12", False), ("...", False), ("Page 1", True), ("日本語", True), ("नमस्ते", True)],
)
def test_usable_text_detection(text: str, usable: bool) -> None:
    assert has_usable_text(text) is usable
