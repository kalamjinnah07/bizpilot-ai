import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = "1"

# Every statement that touches user-controlled values uses bound parameters elsewhere;
# the DDL below contains no interpolated values.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS index_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    document_id       TEXT PRIMARY KEY,
    owner_id          TEXT NOT NULL,
    workspace_id      TEXT NOT NULL,
    display_name      TEXT NOT NULL,
    storage_name      TEXT NOT NULL,
    sha256            TEXT NOT NULL,
    size_bytes        INTEGER NOT NULL,
    page_count        INTEGER NOT NULL,
    status            TEXT NOT NULL DEFAULT 'uploaded',
    created_at        TEXT NOT NULL,
    index_status      TEXT NOT NULL DEFAULT 'not_indexed'
                      CHECK (index_status IN ('not_indexed', 'indexing', 'indexed')),
    index_fingerprint TEXT,
    indexed_at        TEXT,
    UNIQUE (owner_id, sha256)
);
CREATE INDEX IF NOT EXISTS idx_documents_scope ON documents (owner_id, workspace_id, index_status);

CREATE TABLE IF NOT EXISTS pages (
    document_id TEXT NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    status      TEXT NOT NULL,
    text        TEXT NOT NULL,
    PRIMARY KEY (document_id, page_number)
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id  TEXT NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    chunk_index  INTEGER NOT NULL,
    page_number  INTEGER NOT NULL,
    start_offset INTEGER NOT NULL,
    end_offset   INTEGER NOT NULL,
    text         TEXT NOT NULL,
    UNIQUE (document_id, chunk_index)
);

CREATE TABLE IF NOT EXISTS chunk_vectors (
    chunk_id  INTEGER PRIMARY KEY REFERENCES chunks (chunk_id) ON DELETE CASCADE,
    model_id  TEXT NOT NULL,
    dimension INTEGER NOT NULL,
    vector    BLOB NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text,
    content = 'chunks',
    content_rowid = 'chunk_id',
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts (rowid, text) VALUES (new.chunk_id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts (chunks_fts, rowid, text) VALUES ('delete', old.chunk_id, old.text);
END;
"""


class SqliteUnavailableError(RuntimeError):
    pass


class SqliteDatabase:
    """Thin wrapper that opens short-lived connections to one local SQLite file.

    A new connection per operation keeps it safe to use from FastAPI's worker threads.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _open(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection; commit on success, roll back on any error, always close."""
        connection = self._open()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        connection = self._open()
        try:
            try:
                connection.execute("CREATE VIRTUAL TABLE temp.fts5_probe USING fts5(x)")
                connection.execute("DROP TABLE temp.fts5_probe")
            except sqlite3.OperationalError:
                raise SqliteUnavailableError("This Python build of SQLite does not include FTS5.") from None
            connection.execute("PRAGMA journal_mode = WAL")
            with connection:
                connection.executescript(_SCHEMA)
                connection.execute(
                    "INSERT OR IGNORE INTO index_meta (key, value) VALUES ('schema_version', ?)",
                    (SCHEMA_VERSION,),
                )
        finally:
            connection.close()
