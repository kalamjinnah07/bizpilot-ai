import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject

from app.api.routes.documents import get_ingestion_service
from app.main import app
from app.rag.access import DEMO_PRINCIPAL
from app.rag.ingestion.service import DocumentIngestionService
from app.rag.ingestion.storage import UploadStorage
from app.rag.store.memory import InMemoryDocumentRepository


def build_pdf(pages: int = 1, *, encrypt: str | None = None, js: bool = False,
              attachment: bool = False, open_action_js: bool = False) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if js:
        writer._root_object[NameObject("/Names")] = DictionaryObject(
            {NameObject("/JavaScript"): DictionaryObject({NameObject("/Names"): ArrayObject()})}
        )
    if attachment:
        writer.add_attachment("note.txt", b"hello")
    if open_action_js:
        writer._root_object[NameObject("/OpenAction")] = DictionaryObject(
            {NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("app.alert(1)")}
        )
    if encrypt:
        writer.encrypt(encrypt)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture
def uploads_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def repository() -> InMemoryDocumentRepository:
    return InMemoryDocumentRepository()


@pytest.fixture
def make_service(uploads_dir, repository):
    def factory(max_bytes: int = 10 * 1024 * 1024, max_pages: int = 200) -> DocumentIngestionService:
        return DocumentIngestionService(
            UploadStorage(uploads_dir), repository, DEMO_PRINCIPAL, max_bytes=max_bytes, max_pages=max_pages
        )

    return factory


@pytest.fixture
def api(make_service):
    """Returns (client, set_limits). The service is re-created with the requested limits."""
    holder = {"service": make_service()}
    app.dependency_overrides[get_ingestion_service] = lambda: holder["service"]
    client = TestClient(app)

    def set_limits(**kwargs) -> None:
        holder["service"] = make_service(**kwargs)

    yield client, set_limits
    app.dependency_overrides.clear()


def upload(client, content: bytes, filename: str = "report.pdf", content_type: str = "application/pdf"):
    return client.post("/api/v1/documents", files={"file": (filename, content, content_type)})


def stored_files(uploads_dir: Path) -> list[str]:
    return sorted(p.name for p in uploads_dir.iterdir()) if uploads_dir.exists() else []


# ---- Phase 3.3: persistent index fixtures (temporary SQLite, offline hash embeddings) ----------

import asyncio  # noqa: E402
import io  # noqa: E402

from app.api.deps import get_core_runtime, get_search_runtime  # noqa: E402
from app.rag.embeddings.hash_provider import HashEmbeddingProvider  # noqa: E402
from app.rag.runtime import build_core, build_search  # noqa: E402

CHUNK_SIZE, CHUNK_OVERLAP = 200, 40


def make_core(data_dir: Path):
    return build_core(
        data_dir, max_bytes=10 * 1024 * 1024, max_pages=200, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
    )


def make_search(core, embedder=None, **kwargs):
    return build_search(
        core, embedder or HashEmbeddingProvider(256),
        top_k=kwargs.get("top_k", 5), min_score=kwargs.get("min_score", 0.1), rrf_k=kwargs.get("rrf_k", 60),
    )


def ingest_pdf(core, pages, filename="doc.pdf"):
    """Upload a generated text PDF through the real ingestion service; returns the DocumentRecord."""
    from pdf_text import build_text_pdf

    stream = io.BytesIO(build_text_pdf(pages))

    async def read(n: int) -> bytes:
        return stream.read(n)

    return asyncio.run(core.ingestion.ingest(filename, read))


def index_doc(search, document_id, **kwargs):
    return asyncio.run(search.indexer.index(document_id, **kwargs))


@pytest.fixture
def core(tmp_path):
    return make_core(tmp_path / "data")


@pytest.fixture
def search(core):
    return make_search(core)


@pytest.fixture
def rag_client(core, search):
    app.dependency_overrides[get_core_runtime] = lambda: core
    app.dependency_overrides[get_search_runtime] = lambda: search
    yield TestClient(app)
    app.dependency_overrides.clear()
