from dataclasses import dataclass
from pathlib import Path

from app.core.settings import Settings
from app.rag.access import DEMO_PRINCIPAL, Principal
from app.rag.embeddings.base import EmbeddingProvider
from app.rag.indexing import DocumentIndexService
from app.rag.ingestion.extractor import PypdfExtractor
from app.rag.ingestion.service import DocumentIngestionService
from app.rag.ingestion.storage import UploadStorage
from app.rag.ingestion.text_service import DocumentTextService
from app.rag.retrieval import HybridRetriever
from app.rag.store.sqlite_db import SqliteDatabase
from app.rag.store.sqlite_index import SqliteChunkIndex
from app.rag.store.sqlite_repository import SqliteDocumentRepository
from app.rag.store.sqlite_vectors import SqliteVectorStore


def resolve_data_dir(settings: Settings, service_root: Path) -> Path:
    data_dir = Path(settings.rag_data_dir)
    return data_dir if data_dir.is_absolute() else service_root / data_dir


@dataclass(frozen=True)
class CoreRuntime:
    """Persistent storage and ingestion. Needs no embedding model, so uploads never depend on one."""

    data_dir: Path
    principal: Principal
    database: SqliteDatabase
    repository: SqliteDocumentRepository
    storage: UploadStorage
    ingestion: DocumentIngestionService
    text_service: DocumentTextService
    index: SqliteChunkIndex
    vectors: SqliteVectorStore


@dataclass(frozen=True)
class SearchRuntime:
    """Indexing and retrieval, which do need an embedding provider."""

    embedder: EmbeddingProvider
    indexer: DocumentIndexService
    retriever: HybridRetriever


def build_core(
    data_dir: Path,
    *,
    db_filename: str = "rag.sqlite3",
    max_bytes: int,
    max_pages: int,
    chunk_size: int,
    chunk_overlap: int,
    principal: Principal = DEMO_PRINCIPAL,
) -> CoreRuntime:
    database = SqliteDatabase(data_dir / db_filename)
    repository = SqliteDocumentRepository(database)
    storage = UploadStorage(data_dir / "uploads")
    ingestion = DocumentIngestionService(
        storage, repository, principal, max_bytes=max_bytes, max_pages=max_pages
    )
    text_service = DocumentTextService(
        storage, repository, principal, PypdfExtractor(),
        chunk_size=chunk_size, chunk_overlap=chunk_overlap, max_pages=max_pages,
    )
    return CoreRuntime(
        data_dir, principal, database, repository, storage, ingestion, text_service,
        SqliteChunkIndex(database), SqliteVectorStore(database),
    )


def build_search(
    core: CoreRuntime,
    embedder: EmbeddingProvider,
    *,
    top_k: int,
    min_score: float,
    rrf_k: int,
) -> SearchRuntime:
    indexer = DocumentIndexService(
        core.repository, core.index, core.vectors, embedder, core.text_service, core.storage, core.principal
    )
    retriever = HybridRetriever(
        core.index, core.vectors, embedder, top_k=top_k, min_score=min_score, rrf_k=rrf_k
    )
    return SearchRuntime(embedder, indexer, retriever)


def build_core_from_settings(settings: Settings, service_root: Path) -> CoreRuntime:
    return build_core(
        resolve_data_dir(settings, service_root),
        db_filename=settings.rag_db_filename,
        max_bytes=settings.rag_max_upload_bytes,
        max_pages=settings.rag_max_pages,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
