import logging
from pathlib import Path

from pypdf import PdfReader
from pypdf.generic import DictionaryObject

from app.rag.ingestion.errors import DocumentRejected

logger = logging.getLogger(__name__)

PDF_MAGIC = b"%PDF-"
_EOF_WINDOW = 1024
_DANGEROUS_ACTIONS = {"/JavaScript", "/Launch"}


def has_pdf_magic(first_bytes: bytes) -> bool:
    return first_bytes.startswith(PDF_MAGIC)


def _has_eof_marker(path: Path) -> bool:
    size = path.stat().st_size
    with path.open("rb") as handle:
        handle.seek(max(0, size - _EOF_WINDOW))
        return b"%%EOF" in handle.read()


def _has_active_or_embedded_content(reader: PdfReader) -> bool:
    """Static check of the document catalog only. Nothing is executed or rendered."""
    root = reader.root_object
    if "/AA" in root:
        return True
    open_action = root.get("/OpenAction")
    if open_action is not None:
        action = open_action.get_object()
        if isinstance(action, DictionaryObject) and action.get("/S") in _DANGEROUS_ACTIONS:
            return True
    names = root.get("/Names")
    if names is not None:
        names = names.get_object()
        if isinstance(names, DictionaryObject) and ("/JavaScript" in names or "/EmbeddedFiles" in names):
            return True
    return False


def inspect_pdf(path: Path, max_pages: int) -> int:
    """Parse the stored file with pypdf and return its page count, or raise DocumentRejected."""
    try:
        if not _has_eof_marker(path):
            raise DocumentRejected("malformed_pdf")
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            raise DocumentRejected("encrypted_pdf")
        page_count = len(reader.pages)
        if page_count < 1:
            raise DocumentRejected("malformed_pdf")
        if page_count > max_pages:
            raise DocumentRejected("too_many_pages")
        reader.pages[0]  # force the page tree to resolve
        if _has_active_or_embedded_content(reader):
            raise DocumentRejected("unsupported_pdf")
        return page_count
    except DocumentRejected:
        raise
    except Exception as error:  # pypdf can raise many exception types on hostile input
        logger.warning("PDF validation failed (%s)", type(error).__name__)
        raise DocumentRejected("malformed_pdf") from None
