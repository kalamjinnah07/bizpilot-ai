import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

from pypdf import PdfReader

logger = logging.getLogger(__name__)

PageStatus = Literal["ok", "needs_ocr", "error"]

# A page with fewer letters/digits than this is treated as having no usable text
# (typically a scanned image, or a page holding only a stamped number). OCR is not
# performed in this phase; such pages are only flagged.
MIN_USABLE_ALNUM_CHARS = 3
MAX_PAGE_CHARS = 500_000
MAX_TOTAL_CHARS = 5_000_000


class ExtractionError(Exception):
    """The document could not be read as a whole. Carries no file content or paths."""


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int  # one-based, as in a PDF viewer
    text: str  # normalised; empty unless status == "ok"
    status: PageStatus


@runtime_checkable
class PdfExtractor(Protocol):
    def extract_pages(self, path: Path) -> list[ExtractedPage]:
        """Return one ExtractedPage per PDF page, in order, without modifying the file."""
        ...


_LINE_BREAKS = re.compile(r"\r\n|\r|\x0b|\x0c|\u2028|\u2029|\x85")
_INVISIBLE = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f\u00ad\u200b\ufeff]")
_INLINE_SPACE = re.compile(r"[^\S\n]+")
_BLANK_RUNS = re.compile(r"\n{3,}")


def normalize_text(raw: str) -> str:
    """Tidy extracted text while keeping paragraph structure.

    - Unicode is NFC-normalised (not NFKC, which would alter characters).
    - Control characters, soft hyphens and zero-width spaces are dropped; joiners
      (ZWJ/ZWNJ), which matter in several scripts, are kept.
    - Runs of spaces/tabs/NBSP collapse to one space; lines are trimmed.
    - Single line breaks are kept; runs of blank lines become one paragraph break.
    """
    text = unicodedata.normalize("NFC", raw)
    text = _LINE_BREAKS.sub("\n", text)
    text = _INVISIBLE.sub("", text)
    text = _INLINE_SPACE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _BLANK_RUNS.sub("\n\n", text)
    return text.strip()


def has_usable_text(text: str) -> bool:
    return sum(1 for char in text if char.isalnum()) >= MIN_USABLE_ALNUM_CHARS


class PypdfExtractor:
    """Text extraction with pypdf. The file is opened read-only; nothing is executed or rendered."""

    def extract_pages(self, path: Path) -> list[ExtractedPage]:
        try:
            reader = PdfReader(str(path), strict=False)
            if reader.is_encrypted:
                raise ExtractionError("encrypted")
            pages = list(reader.pages)
        except ExtractionError:
            raise
        except Exception as error:
            logger.warning("PDF open failed during extraction (%s)", type(error).__name__)
            raise ExtractionError("unreadable") from None

        results: list[ExtractedPage] = []
        total_chars = 0
        for number, page in enumerate(pages, start=1):
            try:
                raw = page.extract_text() or ""
            except Exception as error:
                logger.warning("Page %d extraction failed (%s)", number, type(error).__name__)
                results.append(ExtractedPage(number, "", "error"))
                continue
            if len(raw) > MAX_PAGE_CHARS:
                raise ExtractionError("page too large")
            text = normalize_text(raw)
            total_chars += len(text)
            if total_chars > MAX_TOTAL_CHARS:
                raise ExtractionError("document too large")
            if has_usable_text(text):
                results.append(ExtractedPage(number, text, "ok"))
            else:
                results.append(ExtractedPage(number, "", "needs_ocr"))
        return results
