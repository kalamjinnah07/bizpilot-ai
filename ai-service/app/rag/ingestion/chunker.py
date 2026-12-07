import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable

from app.rag.ingestion.extractor import ExtractedPage


@dataclass(frozen=True)
class Chunk:
    document_id: str
    chunk_index: int  # sequential across the whole document, starting at 0
    page_number: int  # one-based; a chunk never spans pages
    start_offset: int  # character offsets into that page's normalised text
    end_offset: int  # exclusive; text == page_text[start_offset:end_offset]
    text: str


# Sentence end: Latin punctuation followed by whitespace, or CJK / Devanagari
# full stops, which are not followed by a space.
_SENTENCE_END = re.compile(r"(?<=[.!?\u2026])(?=\s)|(?<=[\u3002\uff01\uff1f\u0964\u0965])")


def _find_break(text: str, pos: int, end: int, prev_end: int, size: int) -> int:
    """Pick where the chunk starting at ``pos`` should end (exclusive, before trailing whitespace).

    Prefers paragraph, then sentence, then line, then word boundaries inside the
    window, never earlier than half a chunk and always past ``prev_end`` so every
    chunk adds new text. Falls back to a hard cut at ``end``.
    """
    n = len(text)
    lo = max(pos + max(1, size // 2), prev_end + 1)
    reach = min(end + 1, n)  # a boundary exactly at `end` is allowed

    index = text.rfind("\n\n", lo, min(end + 2, n))
    if index != -1 and index <= end:
        return index

    last = -1
    for match in _SENTENCE_END.finditer(text, lo, reach):
        if match.start() <= end:  # a zero-width match at the very end of the range could overshoot
            last = match.start()
    if last != -1:
        return last

    index = text.rfind("\n", lo, reach)
    if index != -1:
        return index

    for index in range(min(end, n - 1), lo - 1, -1):
        if text[index].isspace():
            return index

    cut = end
    # Do not split a letter from its combining marks (accents, Indic vowel signs).
    while cut > lo and cut < n and unicodedata.category(text[cut]) in ("Mn", "Mc", "Me"):
        cut -= 1
    return cut


def _trim_end(text: str, pos: int, boundary: int) -> int:
    stop = boundary
    while stop > pos and text[stop - 1].isspace():
        stop -= 1
    return stop


def chunk_page_text(
    document_id: str,
    page_number: int,
    text: str,
    *,
    chunk_size: int,
    chunk_overlap: int,
    start_index: int = 0,
) -> list[Chunk]:
    if chunk_size < 1 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size, and chunk_size positive.")

    n = len(text)
    chunks: list[Chunk] = []
    pos = 0
    prev_end = 0
    while pos < n and text[pos].isspace():
        pos += 1

    while pos < n:
        end = pos + chunk_size
        if end >= n:
            boundary = n
        else:
            boundary = _find_break(text, pos, end, prev_end, chunk_size)

        stop = _trim_end(text, pos, boundary)
        if stop <= prev_end and boundary < n:
            # The chosen break only trimmed back into text already covered (a run of
            # whitespace): cut hard at the window end instead.
            boundary = end
            stop = _trim_end(text, pos, boundary)
            if stop <= prev_end:  # the whole window is whitespace: skip past it
                pos = boundary
                while pos < n and text[pos].isspace():
                    pos += 1
                continue
        if stop <= prev_end:  # only whitespace left: nothing new to add
            break
        chunks.append(Chunk(document_id, start_index + len(chunks), page_number, pos, stop, text[pos:stop]))
        if boundary >= n:
            break

        next_pos = stop - chunk_overlap
        if next_pos <= pos:  # chunk shorter than the overlap: continue after it
            next_pos = boundary
        elif not text[next_pos - 1].isspace() and not text[next_pos].isspace():
            # Start the overlap at a word boundary instead of mid-word when possible.
            for index in range(next_pos, stop):
                if text[index].isspace():
                    next_pos = index + 1
                    break
        prev_end = stop
        pos = max(next_pos, pos + 1)
        while pos < n and text[pos].isspace():
            pos += 1
    return chunks


def chunk_pages(
    document_id: str,
    pages: Iterable[ExtractedPage],
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> list[Chunk]:
    """Chunk each page on its own. Pages without usable text (needs_ocr / error) yield no chunks."""
    chunks: list[Chunk] = []
    for page in pages:
        if page.status != "ok":
            continue
        chunks.extend(
            chunk_page_text(
                document_id,
                page.page_number,
                page.text,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                start_index=len(chunks),
            )
        )
    return chunks
