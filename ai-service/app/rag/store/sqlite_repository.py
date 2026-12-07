import sqlite3

from app.rag.store.base import DocumentRecord, DuplicateDocumentError
from app.rag.store.sqlite_db import SqliteDatabase

_COLUMNS = (
    "document_id, display_name, storage_name, sha256, size_bytes, page_count, "
    "owner_id, workspace_id, created_at, status"
)


def _record(row: sqlite3.Row) -> DocumentRecord:
    return DocumentRecord(
        document_id=row["document_id"],
        display_name=row["display_name"],
        storage_name=row["storage_name"],
        sha256=row["sha256"],
        size_bytes=row["size_bytes"],
        page_count=row["page_count"],
        owner_id=row["owner_id"],
        workspace_id=row["workspace_id"],
        created_at=row["created_at"],
        status=row["status"],
    )


class SqliteDocumentRepository:
    """Persistent document metadata (replaces the Phase 3.1 in-memory repository)."""

    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    def add(self, record: DocumentRecord) -> None:
        try:
            with self._db.connect() as connection:
                connection.execute(
                    f"INSERT INTO documents ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        record.document_id,
                        record.display_name,
                        record.storage_name,
                        record.sha256,
                        record.size_bytes,
                        record.page_count,
                        record.owner_id,
                        record.workspace_id,
                        record.created_at,
                        record.status,
                    ),
                )
        except sqlite3.IntegrityError:
            existing = self.find_by_checksum(record.owner_id, record.sha256)
            if existing is None:  # a different constraint failed (e.g. duplicate id): do not hide it
                raise
            raise DuplicateDocumentError(existing.document_id) from None

    def get(self, document_id: str) -> DocumentRecord | None:
        with self._db.connect() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
        return _record(row) if row else None

    def find_by_checksum(self, owner_id: str, sha256: str) -> DocumentRecord | None:
        with self._db.connect() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM documents WHERE owner_id = ? AND sha256 = ?", (owner_id, sha256)
            ).fetchone()
        return _record(row) if row else None
