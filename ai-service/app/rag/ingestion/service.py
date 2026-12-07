import logging
from datetime import datetime, timezone

from starlette.concurrency import run_in_threadpool

from app.rag.access import Principal
from app.rag.ingestion.errors import DocumentRejected
from app.rag.ingestion.filenames import has_pdf_extension, sanitize_display_name
from app.rag.ingestion.storage import Reader, UploadStorage
from app.rag.ingestion.validators import inspect_pdf
from app.rag.store.base import DocumentRecord, DocumentRepository, DuplicateDocumentError

logger = logging.getLogger(__name__)


class DocumentIngestionService:
    def __init__(
        self,
        storage: UploadStorage,
        repository: DocumentRepository,
        principal: Principal,
        *,
        max_bytes: int,
        max_pages: int,
    ) -> None:
        self._storage = storage
        self._repository = repository
        self._principal = principal
        self._max_bytes = max_bytes
        self._max_pages = max_pages

    @property
    def storage(self) -> UploadStorage:
        return self._storage

    @property
    def repository(self) -> DocumentRepository:
        return self._repository

    @property
    def principal(self) -> Principal:
        return self._principal

    async def ingest(self, filename: str | None, read: Reader) -> DocumentRecord:
        if not has_pdf_extension(filename):
            raise DocumentRejected("unsupported_type")

        staged = await self._storage.stage(read, self._max_bytes)
        committed = False
        try:
            page_count = await run_in_threadpool(inspect_pdf, staged.temp_path, self._max_pages)
            self._storage.commit(staged)
            committed = True
            record = DocumentRecord(
                document_id=staged.document_id,
                display_name=sanitize_display_name(filename),
                storage_name=staged.final_path.name,
                sha256=staged.sha256,
                size_bytes=staged.size_bytes,
                page_count=page_count,
                owner_id=self._principal.owner_id,
                workspace_id=self._principal.workspace_id,
                created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
            self._repository.add(record)
        except DuplicateDocumentError as duplicate:
            self._cleanup(staged, committed)
            raise DocumentRejected("duplicate", duplicate.existing_document_id) from None
        except BaseException:
            self._cleanup(staged, committed)
            raise
        logger.info("Document stored (%s, %d bytes, %d pages)", record.document_id, record.size_bytes, page_count)
        return record

    def _cleanup(self, staged, committed: bool) -> None:
        self._storage.discard(staged.temp_path)
        if committed:
            self._storage.discard(staged.final_path)
