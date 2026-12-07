import threading

from app.rag.store.base import DocumentRecord, DuplicateDocumentError


class InMemoryDocumentRepository:
    """Temporary repository. Metadata is lost on restart (files stay on disk).

    Replaced by a SQLite-backed repository in a later phase.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, DocumentRecord] = {}

    def add(self, record: DocumentRecord) -> None:
        with self._lock:
            existing = self._find(record.owner_id, record.sha256)
            if existing is not None:
                raise DuplicateDocumentError(existing.document_id)
            self._by_id[record.document_id] = record

    def get(self, document_id: str) -> DocumentRecord | None:
        with self._lock:
            return self._by_id.get(document_id)

    def find_by_checksum(self, owner_id: str, sha256: str) -> DocumentRecord | None:
        with self._lock:
            return self._find(owner_id, sha256)

    def _find(self, owner_id: str, sha256: str) -> DocumentRecord | None:
        for record in self._by_id.values():
            if record.owner_id == owner_id and record.sha256 == sha256:
                return record
        return None
