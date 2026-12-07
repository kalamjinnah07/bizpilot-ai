import random

import pytest

from app.rag.ingestion.chunker import Chunk, chunk_page_text, chunk_pages
from app.rag.ingestion.extractor import ExtractedPage

DOC = "doc1"


def chunks_of(text: str, size: int = 200, overlap: int = 40, **kwargs) -> list[Chunk]:
    return chunk_page_text(DOC, 1, text, chunk_size=size, chunk_overlap=overlap, **kwargs)


def assert_invariants(text: str, chunks: list[Chunk], size: int, overlap: int) -> None:
    previous_start = previous_end = -1
    for expected_index, chunk in enumerate(chunks):
        assert chunk.chunk_index == expected_index
        assert chunk.document_id == DOC
        assert chunk.text and chunk.text == chunk.text.strip()
        assert chunk.text == text[chunk.start_offset : chunk.end_offset]
        assert len(chunk.text) <= size
        assert chunk.start_offset > previous_start  # always progresses
        assert chunk.end_offset > previous_end  # always adds new text
        if previous_end != -1:
            assert text[previous_end : chunk.start_offset].strip() == ""  # only whitespace may separate chunks
            assert previous_end - chunk.start_offset <= overlap
        previous_start, previous_end = chunk.start_offset, chunk.end_offset
    if text.strip():
        assert chunks[0].start_offset == len(text) - len(text.lstrip())
        assert chunks[-1].end_offset == len(text.rstrip())  # everything is covered


def test_short_text_is_a_single_chunk() -> None:
    chunks = chunks_of("Short page of text.")
    assert [(c.chunk_index, c.page_number, c.start_offset, c.end_offset, c.text) for c in chunks] == [
        (0, 1, 0, 19, "Short page of text.")
    ]


@pytest.mark.parametrize("text", ["", "   ", "\n\n \n"])
def test_blank_text_yields_no_chunks(text: str) -> None:
    assert chunks_of(text) == []


def test_leading_and_trailing_whitespace_is_excluded_from_offsets() -> None:
    chunk = chunks_of("   padded text  \n")[0]
    assert (chunk.start_offset, chunk.end_offset, chunk.text) == (3, 14, "padded text")


def test_prefers_paragraph_boundaries() -> None:
    first = "First paragraph sentence. " * 5
    second = "Second paragraph sentence. " * 5
    text = first.strip() + "\n\n" + second.strip()
    chunks = chunks_of(text, size=len(first) + 40, overlap=20)
    assert chunks[0].text == first.strip()
    assert_invariants(text, chunks, len(first) + 40, 20)


def test_prefers_sentence_boundaries_over_words() -> None:
    text = "The quick brown fox jumps over the lazy dog. " * 12
    chunks = chunks_of(text.strip(), size=150, overlap=30)
    assert len(chunks) > 3
    for chunk in chunks[:-1]:
        assert chunk.text.endswith(".")
    assert_invariants(text.strip(), chunks, 150, 30)


def test_falls_back_to_word_boundaries() -> None:
    text = " ".join(f"word{i}" for i in range(200))
    chunks = chunks_of(text, size=100, overlap=20)
    for chunk in chunks:
        assert not chunk.text[-1].isspace()
    assert all(c.text.split()[-1] in text.split() for c in chunks)  # no cut-off words at chunk ends
    assert_invariants(text, chunks, 100, 20)


def test_overlap_repeats_text_between_neighbours() -> None:
    text = " ".join(f"token{i:03d}" for i in range(120))
    chunks = chunks_of(text, size=120, overlap=40)
    assert len(chunks) > 3
    for before, after in zip(chunks, chunks[1:]):
        shared = text[after.start_offset : before.end_offset]
        assert 0 < len(shared) <= 40
        assert before.text.endswith(shared) and after.text.startswith(shared)


def test_zero_overlap_chunks_do_not_repeat() -> None:
    text = " ".join(f"token{i:03d}" for i in range(120))
    chunks = chunks_of(text, size=120, overlap=0)
    for before, after in zip(chunks, chunks[1:]):
        assert after.start_offset >= before.end_offset
    assert_invariants(text, chunks, 120, 0)


def test_single_token_longer_than_chunk_is_hard_cut_without_looping() -> None:
    text = "x" * 1000
    chunks = chunks_of(text, size=100, overlap=30)
    assert chunks[0].text == "x" * 100
    assert_invariants(text, chunks, 100, 30)


def test_overlap_nearly_as_large_as_chunk_still_terminates() -> None:
    text = " ".join(f"w{i}" for i in range(400))
    chunks = chunks_of(text, size=100, overlap=99)
    assert chunks and len(chunks) < 400
    assert_invariants(text, chunks, 100, 99)


def test_cjk_text_without_spaces_breaks_at_sentence_marks() -> None:
    sentence = "これはテストの文章です。"
    text = sentence * 30
    chunks = chunks_of(text, size=100, overlap=20)
    assert len(chunks) > 3
    for chunk in chunks[:-1]:
        assert chunk.text.endswith("。")
    assert_invariants(text, chunks, 100, 20)


def test_cjk_without_any_punctuation_uses_hard_cuts() -> None:
    text = "日本語" * 200
    chunks = chunks_of(text, size=100, overlap=10)
    assert_invariants(text, chunks, 100, 10)
    assert "".join(text[c.start_offset : c.end_offset] for c in chunks[:1]) == text[:100]


def test_combining_marks_are_not_separated_from_their_base_letter() -> None:
    text = "é" * 300  # 'e' + combining acute, no spaces
    chunks = chunks_of(text, size=101, overlap=10)
    for chunk in chunks:
        assert not chunk.text.startswith("́")
    for chunk in chunks[:-1]:
        assert not text[chunk.end_offset].startswith("́")
    assert_invariants(text, chunks, 101, 10)


def test_devanagari_and_cyrillic_text_round_trips() -> None:
    text = ("नमस्ते दुनिया। यह एक परीक्षण है। " + "Привет мир. Это тест. ") * 15
    chunks = chunks_of(text.strip(), size=120, overlap=25)
    assert_invariants(text.strip(), chunks, 120, 25)
    assert "".join(c.text for c in chunks).replace(" ", "")  # non-empty, valid str
    for chunk in chunks:
        chunk.text.encode("utf-8")  # no broken surrogates


def test_offsets_index_normalised_page_text_exactly() -> None:
    text = "Alpha beta gamma.\nDelta epsilon.\n\nZeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma."
    for chunk in chunks_of(text, size=40, overlap=8):
        assert text[chunk.start_offset : chunk.end_offset] == chunk.text


def test_randomised_texts_always_satisfy_invariants() -> None:
    rng = random.Random(1234)
    alphabet = ["word", "a", "longerword", ".", "!", "\n", "\n\n", "。", "é", "  ", "नमस्ते", "x" * 40]
    for _ in range(300):
        text = "".join(rng.choice(alphabet) + rng.choice(["", " ", " "]) for _ in range(rng.randint(0, 120)))
        size = rng.randint(100, 300)
        overlap = rng.randint(0, size - 1)
        chunks = chunk_page_text(DOC, 1, text, chunk_size=size, chunk_overlap=overlap)
        assert_invariants(text, chunks, size, overlap)


@pytest.mark.parametrize("size, overlap", [(100, 100), (100, 150), (0, 0), (100, -1)])
def test_invalid_settings_are_rejected(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        chunk_page_text(DOC, 1, "text", chunk_size=size, chunk_overlap=overlap)


# ---- page awareness ------------------------------------------------------------------------


def make_pages() -> list[ExtractedPage]:
    long_a = ("Alpha sentence about invoices. " * 20).strip()
    long_b = ("Bravo sentence about tasks. " * 20).strip()
    return [
        ExtractedPage(1, long_a, "ok"),
        ExtractedPage(2, "", "needs_ocr"),
        ExtractedPage(3, long_b, "ok"),
        ExtractedPage(4, "", "error"),
        ExtractedPage(5, "Short last page.", "ok"),
    ]


def test_chunks_never_cross_pages_and_keep_page_numbers() -> None:
    pages = make_pages()
    chunks = chunk_pages(DOC, pages, chunk_size=150, chunk_overlap=30)
    by_number = {p.page_number: p for p in pages}

    assert {c.page_number for c in chunks} == {1, 3, 5}  # skipped pages produce nothing
    for chunk in chunks:
        page_text = by_number[chunk.page_number].text
        assert page_text[chunk.start_offset : chunk.end_offset] == chunk.text
    assert "Alpha" not in "".join(c.text for c in chunks if c.page_number == 3)
    assert "Bravo" not in "".join(c.text for c in chunks if c.page_number == 1)


def test_chunk_index_is_sequential_across_the_document() -> None:
    chunks = chunk_pages(DOC, make_pages(), chunk_size=150, chunk_overlap=30)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert [c.page_number for c in chunks] == sorted(c.page_number for c in chunks)


def test_offsets_restart_on_each_page() -> None:
    chunks = chunk_pages(DOC, make_pages(), chunk_size=150, chunk_overlap=30)
    first_of_page = {}
    for chunk in chunks:
        first_of_page.setdefault(chunk.page_number, chunk)
    assert all(c.start_offset == 0 for c in first_of_page.values())


def test_no_pages_or_only_ocr_pages_yield_no_chunks() -> None:
    assert chunk_pages(DOC, [], chunk_size=150, chunk_overlap=30) == []
    assert chunk_pages(DOC, [ExtractedPage(1, "", "needs_ocr")], chunk_size=150, chunk_overlap=30) == []
