import hashlib
import logging
from dataclasses import dataclass
from typing import Literal

import numpy as np
from starlette.concurrency import run_in_threadpool

from app.rag.access import Principal
from app.rag.embeddings.base import EmbeddingProvider
from app.rag.embeddings.errors import EmbeddingProviderUnavailable
from app.rag.ingestion.storage import UploadStorage
from app.rag.ingestion.text_service import DocumentTextService
from app.rag.store.base import DocumentRepository
from app.rag.store.sqlite_index import SqliteChunkIndex
from app.rag.store.vector_base import IncompatibleEmbeddingError, VectorStore

logger = logging.getLogger(__name__)

FINGERPRINT_VERSION = "v1"
EMBED_BATCH = 64

# code -> (HTTP status, safe public message)
INDEXING_ERRORS: dict[str, tuple[int, str]] = {
    "not_found": (404, "Document not found."),
    "embedding_unavailable": (503, "The embedding provider is not available."),
    "embedding_failed": (502, "The embedding provider failed to process the document."),
    "embedding_model_mismatch": (
        409,
        "The index was built with a different embedding model or dimension; documents cannot be mixed.",
    ),
}


class IndexingError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

    @property
    def status_code(self) -> int:
        return INDEXING_ERRORS[self.code][0]

    @property
    def message(self) -> str:
        return INDEXING_ERRORS[self.code][1]


@dataclass(frozen=True)
class IndexResult:
    document_id: str
    status: Literal["indexed", "already_indexed"]
    page_count: int
    chunk_count: int
    embedding_model: str
    embedding_dimension: int


class DocumentIndexService:
    """Extracts, chunks, embeds and stores a document so it can be searched; also deletes documents.

    Re-indexing is idempotent: the previous pages, chunks and vectors are replaced in
    one step, and an unchanged document is skipped entirely.
    """

    def __init__(
        self,
        repository: DocumentRepository,
        index: SqliteChunkIndex,
        vector_store: VectorStore,
        embedder: EmbeddingProvider,
        text_service: DocumentTextService,
        storage: UploadStorage,
        principal: Principal,
    ) -> None:
        self._repository = repository
        self._index = index
        self._vectors = vector_store
        self._embedder = embedder
        self._text = text_service
        self._storage = storage
        self._principal = principal

    def _record(self, document_id: str):
        record = self._repository.get(document_id)
        if record is None or (record.owner_id, record.workspace_id) != (
            self._principal.owner_id,
            self._principal.workspace_id,
        ):
            raise IndexingError("not_found")
        return record

    def _fingerprint(self, sha256: str) -> str:
        parts = (
            FINGERPRINT_VERSION,
            sha256,
            self._embedder.model_id,
            str(self._embedder.dimension),
            str(self._text.chunk_size),
            str(self._text.chunk_overlap),
        )
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

    def _embed(self, texts: list[str]) -> np.ndarray:
        dimension = self._embedder.dimension
        if not texts:
            return np.zeros((0, dimension), dtype=np.float32)
        blocks = [self._embedder.embed_documents(texts[i : i + EMBED_BATCH]) for i in range(0, len(texts), EMBED_BATCH)]
        matrix = np.vstack(blocks).astype(np.float32, copy=False)
        if matrix.shape != (len(texts), dimension) or not np.isfinite(matrix).all():
            raise ValueError("embedding provider returned an invalid result")
        return matrix

    async def index(self, document_id: str, *, force: bool = False) -> IndexResult:
        record = self._record(document_id)
        fingerprint = self._fingerprint(record.sha256)
        model_id, dimension = self._embedder.model_id, self._embedder.dimension

        if not force and self._index.get_index_state(document_id) == ("indexed", fingerprint):
            return IndexResult(
                document_id, "already_indexed", record.page_count, self._index.chunk_count(document_id),
                model_id, dimension,
            )

        extracted = await self._text.inspect(document_id)  # raises TextInspectionError on bad/missing files
        chunks = extracted.chunks
        try:
            vectors = await run_in_threadpool(self._embed, [chunk.text for chunk in chunks])
        except EmbeddingProviderUnavailable:
            raise IndexingError("embedding_unavailable") from None
        except Exception as error:
            logger.error("Embedding failed (%s)", type(error).__name__)
            raise IndexingError("embedding_failed") from None

        try:
            if chunks:
                # Refuse a mismatching model before anything is changed, so the old index survives.
                self._vectors.ensure_compatible(model_id, dimension)
            self._index.replace_document_content(document_id, extracted.pages, chunks)
            if chunks:
                self._vectors.upsert(document_id, [c.chunk_index for c in chunks], vectors, model_id=model_id)
            self._index.mark_indexed(document_id, fingerprint)
        except IncompatibleEmbeddingError:
            raise IndexingError("embedding_model_mismatch") from None
        except LookupError:
            raise IndexingError("not_found") from None  # deleted while indexing

        return IndexResult(document_id, "indexed", len(extracted.pages), len(chunks), model_id, dimension)

    def delete(self, document_id: str) -> None:
        """Remove the document, its pages, chunks, keyword entries and vectors, then its stored file."""
        record = self._record(document_id)
        if not self._index.delete_document(document_id, self._principal):
            raise IndexingError("not_found")
        try:
            self._storage.discard(self._storage.existing_path(record.storage_name))
        except (FileNotFoundError, OSError):
            pass  # the database no longer references the file; nothing else to clean up
