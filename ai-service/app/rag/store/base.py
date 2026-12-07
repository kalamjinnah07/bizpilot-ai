from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DocumentRecord:
    document_id: str
    display_name: str  # sanitised, for display only; never used as a path
    storage_name: str  # server-generated "<uuid>.pdf" inside the uploads directory
    sha256: str
    size_bytes: int
    page_count: int
    owner_id: str
    workspace_id: str
    created_at: str  # UTC ISO-8601
    status: str = "uploaded"


class DuplicateDocumentError(Exception):
    def __init__(self, existing_document_id: str) -> None:
        super().__init__("duplicate document")
        self.existing_document_id = existing_document_id


class DocumentRepository(Protocol):
    def add(self, record: DocumentRecord) -> None:
        """Store a record. Raise DuplicateDocumentError if the owner already has this checksum."""
        ...

    def get(self, document_id: str) -> DocumentRecord | None: ...

    def find_by_checksum(self, owner_id: str, sha256: str) -> DocumentRecord | None: ...
