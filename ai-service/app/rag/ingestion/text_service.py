import hashlib
import logging
from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool

from app.rag.access import Principal
from app.rag.ingestion.chunker import Chunk, chunk_pages
from app.rag.ingestion.extractor import ExtractedPage, ExtractionError, PdfExtractor
from app.rag.ingestion.storage import UploadStorage
from app.rag.store.base import DocumentRecord, DocumentRepository

logger = logging.getLogger(__name__)

# code -> (HTTP status, safe public message)
TEXT_ERRORS: dict[str, tuple[int, str]] = {
    "not_found": (404, "Document not found."),
    "page_not_found": (404, "Page not found in this document."),
    "file_unavailable": (410, "The stored document file is missing or has changed."),
    "extraction_failed": (422, "The document text could not be extracted."),
}


class TextInspectionError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

    @property
    def status_code(self) -> int:
        return TEXT_ERRORS[self.code][0]

    @property
    def message(self) -> str:
        return TEXT_ERRORS[self.code][1]


@dataclass(frozen=True)
class DocumentText:
    record: DocumentRecord
    pages: list[ExtractedPage]
    chunks: list[Chunk]
    chunk_size: int
    chunk_overlap: int


def _sha256_of(path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(64 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class DocumentTextService:
    """Extracts and chunks an already-uploaded PDF on demand. Nothing is persisted or modified."""

    def __init__(
        self,
        storage: UploadStorage,
        repository: DocumentRepository,
        principal: Principal,
        extractor: PdfExtractor,
        *,
        chunk_size: int,
        chunk_overlap: int,
        max_pages: int,
    ) -> None:
        self._storage = storage
        self._repository = repository
        self._principal = principal
        self._extractor = extractor
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._max_pages = max_pages

    @property
    def chunk_size(self) -> int:
        return self._chunk_size

    @property
    def chunk_overlap(self) -> int:
        return self._chunk_overlap

    async def inspect(self, document_id: str) -> DocumentText:
        record = self._repository.get(document_id)
        # Prototype: one demo identity. The owner check keeps the seam for real ownership later.
        if record is None or record.owner_id != self._principal.owner_id:
            raise TextInspectionError("not_found")
        try:
            path = self._storage.existing_path(record.storage_name)
        except (FileNotFoundError, OSError):
            raise TextInspectionError("file_unavailable") from None

        try:
            pages = await run_in_threadpool(self._load_pages, path, record.sha256)
        except FileNotFoundError:
            raise TextInspectionError("file_unavailable") from None
        except OSError:
            raise TextInspectionError("file_unavailable") from None
        except ExtractionError:
            raise TextInspectionError("extraction_failed") from None
        except TextInspectionError:
            raise
        except Exception as error:
            logger.error("Unexpected extraction failure (%s)", type(error).__name__)
            raise TextInspectionError("extraction_failed") from None

        chunks = chunk_pages(record.document_id, pages, chunk_size=self._chunk_size, chunk_overlap=self._chunk_overlap)
        return DocumentText(record, pages, chunks, self._chunk_size, self._chunk_overlap)

    def _load_pages(self, path, expected_sha256: str) -> list[ExtractedPage]:
        if _sha256_of(path) != expected_sha256:
            raise TextInspectionError("file_unavailable")
        pages = self._extractor.extract_pages(path)
        if len(pages) > self._max_pages:
            raise ExtractionError("too many pages")
        return pages
