import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Sequence

from app.rag.access import Principal
from app.rag.ingestion.chunker import Chunk
from app.rag.ingestion.extractor import ExtractedPage
from app.rag.store.sqlite_db import SqliteDatabase
from app.rag.store.vector_base import ChunkKey

_WORD = re.compile(r"\w+", re.UNICODE)
MAX_QUERY_TOKENS = 32
_META_KEYS = ("embedding_model_id", "embedding_dimension")


@dataclass(frozen=True)
class KeywordHit:
    key: ChunkKey
    score: float  # positive; larger is a better BM25 match


@dataclass(frozen=True)
class ChunkDetails:
    key: ChunkKey
    document_name: str
    page_number: int
    start_offset: int
    end_offset: int
    text: str


def build_fts_query(query: str) -> str | None:
    """Turn free text into a safe FTS5 expression: quoted word tokens joined with OR.

    Only word characters survive tokenisation, so user input can never inject FTS5
    operators. Returns None when the query holds no searchable words.
    """
    tokens: list[str] = []
    for token in _WORD.findall(query.lower()):
        if token not in tokens:
            tokens.append(token)
        if len(tokens) >= MAX_QUERY_TOKENS:
            break
    if not tokens:
        return None
    return " OR ".join(f'"{token}"' for token in tokens)


class SqliteChunkIndex:
    """Pages, chunks and the FTS5 keyword index. Every read applies the principal's scope in SQL."""

    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    # ---- writing ------------------------------------------------------------------------

    def get_index_state(self, document_id: str) -> tuple[str, str | None] | None:
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT index_status, index_fingerprint FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
        return (row["index_status"], row["index_fingerprint"]) if row else None

    def chunk_count(self, document_id: str) -> int:
        with self._db.connect() as connection:
            row = connection.execute("SELECT COUNT(*) FROM chunks WHERE document_id = ?", (document_id,)).fetchone()
        return int(row[0])

    def replace_document_content(
        self,
        document_id: str,
        pages: Sequence[ExtractedPage],
        chunks: Sequence[Chunk],
    ) -> None:
        """Atomically replace a document's pages and chunks and mark it as 'indexing'.

        Re-running with the same input leaves exactly one copy of each page and chunk.
        The document stays invisible to search until mark_indexed() is called.
        """
        with self._db.connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
            if exists is None:
                raise LookupError("document does not exist")
            connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))  # cascades vectors
            connection.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))
            connection.executemany(
                "INSERT INTO pages (document_id, page_number, status, text) VALUES (?, ?, ?, ?)",
                [(document_id, p.page_number, p.status, p.text) for p in pages],
            )
            connection.executemany(
                "INSERT INTO chunks (document_id, chunk_index, page_number, start_offset, end_offset, text) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [(document_id, c.chunk_index, c.page_number, c.start_offset, c.end_offset, c.text) for c in chunks],
            )
            connection.execute(
                "UPDATE documents SET index_status = 'indexing', index_fingerprint = NULL, indexed_at = NULL "
                "WHERE document_id = ?",
                (document_id,),
            )

    def mark_indexed(self, document_id: str, fingerprint: str) -> None:
        with self._db.connect() as connection:
            updated = connection.execute(
                "UPDATE documents SET index_status = 'indexed', index_fingerprint = ?, indexed_at = ? "
                "WHERE document_id = ?",
                (fingerprint, datetime.now(timezone.utc).isoformat(timespec="seconds"), document_id),
            ).rowcount
        if updated != 1:
            raise LookupError("document does not exist")

    def delete_document(self, document_id: str, principal: Principal) -> bool:
        """Remove a document and everything derived from it. Returns False if it is not in scope."""
        with self._db.connect() as connection:
            owned = connection.execute(
                "SELECT 1 FROM documents WHERE document_id = ? AND owner_id = ? AND workspace_id = ?",
                (document_id, principal.owner_id, principal.workspace_id),
            ).fetchone()
            if owned is None:
                return False
            connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
            connection.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))  # cascades pages
        return True

    def reset_index(self) -> None:
        """Drop every chunk, vector and the model lock so documents can be re-indexed with another model."""
        with self._db.connect() as connection:
            connection.execute("DELETE FROM chunks")
            connection.execute("DELETE FROM pages")
            connection.execute(
                "DELETE FROM index_meta WHERE key IN (?, ?)", _META_KEYS
            )
            connection.execute(
                "UPDATE documents SET index_status = 'not_indexed', index_fingerprint = NULL, indexed_at = NULL"
            )

    # ---- reading ------------------------------------------------------------------------

    def keyword_search(self, query: str, principal: Principal, limit: int) -> list[KeywordHit]:
        expression = build_fts_query(query)
        if expression is None or limit < 1:
            return []
        with self._db.connect() as connection:
            rows = connection.execute(
                "SELECT c.document_id AS document_id, c.chunk_index AS chunk_index, "
                "       -bm25(chunks_fts) AS score "
                "FROM chunks_fts "
                "JOIN chunks c ON c.chunk_id = chunks_fts.rowid "
                "JOIN documents d ON d.document_id = c.document_id "
                "WHERE chunks_fts MATCH ? "
                "  AND d.owner_id = ? AND d.workspace_id = ? AND d.index_status = 'indexed' "
                "ORDER BY bm25(chunks_fts), c.document_id, c.chunk_index "
                "LIMIT ?",
                (expression, principal.owner_id, principal.workspace_id, limit),
            ).fetchall()
        return [KeywordHit(ChunkKey(r["document_id"], r["chunk_index"]), float(r["score"])) for r in rows]

    def fetch_chunks(self, keys: Sequence[ChunkKey], principal: Principal) -> dict[ChunkKey, ChunkDetails]:
        """Load chunk text and source metadata, again applying scope so stale ids can never leak."""
        if not keys:
            return {}
        pairs = ", ".join("(?, ?)" for _ in keys)  # placeholders only; values are bound below
        parameters: list[object] = [principal.owner_id, principal.workspace_id]
        for key in keys:
            parameters.extend((key.document_id, key.chunk_index))
        with self._db.connect() as connection:
            rows = connection.execute(
                "SELECT c.document_id AS document_id, c.chunk_index AS chunk_index, c.page_number AS page_number, "
                "       c.start_offset AS start_offset, c.end_offset AS end_offset, c.text AS text, "
                "       d.display_name AS display_name "
                "FROM chunks c JOIN documents d ON d.document_id = c.document_id "
                "WHERE d.owner_id = ? AND d.workspace_id = ? AND d.index_status = 'indexed' "
                f"AND (c.document_id, c.chunk_index) IN (VALUES {pairs})",
                parameters,
            ).fetchall()
        details: dict[ChunkKey, ChunkDetails] = {}
        for r in rows:
            key = ChunkKey(r["document_id"], r["chunk_index"])
            details[key] = ChunkDetails(
                key, r["display_name"], r["page_number"], r["start_offset"], r["end_offset"], r["text"]
            )
        return details

    def counts(self) -> dict[str, int]:
        with self._db.connect() as connection:
            return {
                name: int(connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
                for name in ("documents", "pages", "chunks", "chunk_vectors")  # fixed names, not user input
            }
