import sqlite3
from typing import Sequence

import numpy as np
from numpy.typing import NDArray

from app.rag.access import Principal
from app.rag.store.sqlite_db import SqliteDatabase
from app.rag.store.vector_base import ChunkKey, IncompatibleEmbeddingError, VectorHit

_BATCH_ROWS = 2000
_META_MODEL = "embedding_model_id"
_META_DIMENSION = "embedding_dimension"


def _normalise(matrix: NDArray[np.float32]) -> NDArray[np.float32]:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0  # zero vectors stay zero and score 0 against everything
    return (matrix / norms).astype(np.float32, copy=False)


def _locked_model(connection: sqlite3.Connection) -> tuple[str, int] | None:
    rows = dict(
        connection.execute(
            "SELECT key, value FROM index_meta WHERE key IN (?, ?)", (_META_MODEL, _META_DIMENSION)
        ).fetchall()
    )
    if _META_MODEL not in rows:
        return None
    return rows[_META_MODEL], int(rows[_META_DIMENSION])


class SqliteVectorStore:
    """Exact cosine search over float32 vectors stored as BLOBs in the local SQLite index."""

    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    def ensure_compatible(self, model_id: str, dimension: int) -> None:
        with self._db.connect() as connection:
            self._ensure_compatible(connection, model_id, dimension)

    @staticmethod
    def _ensure_compatible(connection: sqlite3.Connection, model_id: str, dimension: int) -> None:
        connection.execute("INSERT OR IGNORE INTO index_meta (key, value) VALUES (?, ?)", (_META_MODEL, model_id))
        connection.execute(
            "INSERT OR IGNORE INTO index_meta (key, value) VALUES (?, ?)", (_META_DIMENSION, str(dimension))
        )
        locked = _locked_model(connection)
        if locked != (model_id, dimension):
            raise IncompatibleEmbeddingError(
                "The index was built with a different embedding model or dimension. "
                "Re-index the documents with the original model, or reset the index."
            )

    def upsert(
        self,
        document_id: str,
        chunk_indexes: Sequence[int],
        vectors: NDArray[np.float32],
        *,
        model_id: str,
    ) -> None:
        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape[0] != len(chunk_indexes):
            raise ValueError("vectors must have shape (number of chunks, dimension).")
        if not np.isfinite(matrix).all():
            raise ValueError("vectors must contain only finite numbers.")
        dimension = int(matrix.shape[1])
        if dimension < 1:
            raise ValueError("vectors must have at least one dimension.")
        matrix = _normalise(matrix)

        with self._db.connect() as connection:
            self._ensure_compatible(connection, model_id, dimension)
            for chunk_index, vector in zip(chunk_indexes, matrix):
                row = connection.execute(
                    "SELECT chunk_id FROM chunks WHERE document_id = ? AND chunk_index = ?",
                    (document_id, int(chunk_index)),
                ).fetchone()
                if row is None:
                    raise ValueError("Cannot store a vector for a chunk that does not exist.")
                connection.execute(
                    "INSERT OR REPLACE INTO chunk_vectors (chunk_id, model_id, dimension, vector) "
                    "VALUES (?, ?, ?, ?)",
                    (row["chunk_id"], model_id, dimension, vector.astype("<f4").tobytes()),
                )

    def delete_document(self, document_id: str) -> None:
        with self._db.connect() as connection:
            connection.execute(
                "DELETE FROM chunk_vectors WHERE chunk_id IN (SELECT chunk_id FROM chunks WHERE document_id = ?)",
                (document_id,),
            )

    def count(self) -> int:
        with self._db.connect() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0])

    def search(
        self,
        query_vector: NDArray[np.float32],
        *,
        principal: Principal,
        model_id: str,
        top_k: int,
        min_score: float,
    ) -> list[VectorHit]:
        query = np.asarray(query_vector, dtype=np.float32)
        if query.ndim != 1 or not np.isfinite(query).all():
            raise ValueError("query_vector must be a finite one-dimensional array.")
        if top_k < 1:
            return []
        query = _normalise(query.reshape(1, -1))[0]

        with self._db.connect() as connection:
            locked = _locked_model(connection)
            if locked is None:
                return []  # nothing has ever been indexed
            if locked != (model_id, int(query.shape[0])):
                raise IncompatibleEmbeddingError(
                    "The query embedding model or dimension does not match the index."
                )
            cursor = connection.execute(
                "SELECT c.document_id, c.chunk_index, v.vector "
                "FROM chunk_vectors v "
                "JOIN chunks c ON c.chunk_id = v.chunk_id "
                "JOIN documents d ON d.document_id = c.document_id "
                "WHERE d.owner_id = ? AND d.workspace_id = ? AND d.index_status = 'indexed' "
                "AND v.model_id = ? AND v.dimension = ?",
                (principal.owner_id, principal.workspace_id, model_id, int(query.shape[0])),
            )
            best: list[tuple[float, str, int]] = []
            expected_bytes = int(query.shape[0]) * 4
            while True:
                rows = cursor.fetchmany(_BATCH_ROWS)
                if not rows:
                    break
                usable = [r for r in rows if len(r["vector"]) == expected_bytes]
                if not usable:
                    continue
                matrix = np.vstack([np.frombuffer(r["vector"], dtype="<f4") for r in usable])
                scores = _normalise(matrix.astype(np.float32)) @ query
                for row, score in zip(usable, scores):
                    if float(score) >= min_score:
                        best.append((float(score), row["document_id"], int(row["chunk_index"])))
                best.sort(key=lambda item: (-item[0], item[1], item[2]))
                del best[top_k:]

        return [VectorHit(ChunkKey(document_id, chunk_index), score) for score, document_id, chunk_index in best]
