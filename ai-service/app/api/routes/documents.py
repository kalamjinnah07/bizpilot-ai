from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile

from app.api.deps import get_core_runtime, get_search_runtime
from app.core.settings import settings
from app.rag.indexing import IndexingError
from app.rag.ingestion.errors import DocumentRejected
from app.rag.ingestion.extractor import PypdfExtractor
from app.rag.ingestion.service import DocumentIngestionService
from app.rag.ingestion.text_service import DocumentTextService, TextInspectionError
from app.rag.runtime import CoreRuntime, SearchRuntime
from app.rag.store.base import DocumentRecord
from app.schemas.document_text import ChunkInfo, DocumentTextResponse, PageInfo, TextSummary
from app.schemas.documents import DocumentResponse
from app.schemas.rag import IndexResponse

router = APIRouter(prefix="/documents", tags=["documents"])


def get_ingestion_service(core: CoreRuntime = Depends(get_core_runtime)) -> DocumentIngestionService:
    return core.ingestion


def _to_response(record: DocumentRecord) -> DocumentResponse:
    return DocumentResponse(
        document_id=record.document_id,
        filename=record.display_name,
        size_bytes=record.size_bytes,
        page_count=record.page_count,
        sha256=record.sha256,
        status="uploaded",
        workspace_id=record.workspace_id,
        created_at=record.created_at,
    )


def get_text_service(ingestion: DocumentIngestionService = Depends(get_ingestion_service)) -> DocumentTextService:
    return DocumentTextService(
        ingestion.storage,
        ingestion.repository,
        ingestion.principal,
        PypdfExtractor(),
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
        max_pages=settings.rag_max_pages,
    )


@router.post("", response_model=DocumentResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    service: DocumentIngestionService = Depends(get_ingestion_service),
) -> DocumentResponse:
    try:
        record = await service.ingest(file.filename, file.read)
    except DocumentRejected as rejection:
        detail: dict[str, str] = {"code": rejection.code, "message": rejection.message}
        if rejection.existing_document_id:
            detail["existing_document_id"] = rejection.existing_document_id
        raise HTTPException(status_code=rejection.status_code, detail=detail) from None
    finally:
        await file.close()
    return _to_response(record)


@router.get("/{document_id}/text", response_model=DocumentTextResponse)
async def inspect_document_text(
    document_id: str,
    include_text: bool = Query(False, description="Include page and chunk text in the response."),
    page: int | None = Query(None, ge=1, description="Restrict pages and chunks to this one-based page."),
    service: DocumentTextService = Depends(get_text_service),
) -> DocumentTextResponse:
    try:
        result = await service.inspect(document_id[:64])
        if page is not None and page > len(result.pages):
            raise TextInspectionError("page_not_found")
    except TextInspectionError as error:
        raise HTTPException(
            status_code=error.status_code, detail={"code": error.code, "message": error.message}
        ) from None

    chunk_counts: dict[int, int] = {}
    for chunk in result.chunks:
        chunk_counts[chunk.page_number] = chunk_counts.get(chunk.page_number, 0) + 1
    selected_pages = [p for p in result.pages if page is None or p.page_number == page]
    selected_chunks = [c for c in result.chunks if page is None or c.page_number == page]
    statuses = [p.status for p in result.pages]
    return DocumentTextResponse(
        document=_to_response(result.record),
        summary=TextSummary(
            pages_total=len(result.pages),
            pages_with_text=statuses.count("ok"),
            pages_needing_ocr=statuses.count("needs_ocr"),
            pages_failed=statuses.count("error"),
            chunk_count=len(result.chunks),
        ),
        chunk_size=result.chunk_size,
        chunk_overlap=result.chunk_overlap,
        pages=[
            PageInfo(
                page_number=p.page_number,
                status=p.status,
                char_count=len(p.text),
                chunk_count=chunk_counts.get(p.page_number, 0),
                text=p.text if include_text else None,
            )
            for p in selected_pages
        ],
        chunks=[
            ChunkInfo(
                document_id=c.document_id,
                chunk_index=c.chunk_index,
                page_number=c.page_number,
                start_offset=c.start_offset,
                end_offset=c.end_offset,
                char_count=len(c.text),
                text=c.text if include_text else None,
            )
            for c in selected_chunks
        ],
    )


@router.post("/{document_id}/index", response_model=IndexResponse)
async def index_document(
    document_id: str,
    force: bool = Query(False, description="Re-index even if the document is already up to date."),
    search: SearchRuntime = Depends(get_search_runtime),
) -> IndexResponse:
    """Extract, chunk, embed and store a document so it becomes searchable. Safe to repeat."""
    try:
        result = await search.indexer.index(document_id[:64], force=force)
    except IndexingError as error:
        raise HTTPException(status_code=error.status_code, detail={"code": error.code, "message": error.message}) from None
    except TextInspectionError as error:
        raise HTTPException(status_code=error.status_code, detail={"code": error.code, "message": error.message}) from None
    return IndexResponse(
        document_id=result.document_id,
        status=result.status,
        page_count=result.page_count,
        chunk_count=result.chunk_count,
        embedding_model=result.embedding_model,
        embedding_dimension=result.embedding_dimension,
    )


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, search: SearchRuntime = Depends(get_search_runtime)) -> Response:
    """Remove a document, its pages, chunks, keyword entries, vectors and stored file."""
    try:
        search.indexer.delete(document_id[:64])
    except IndexingError as error:
        raise HTTPException(status_code=error.status_code, detail={"code": error.code, "message": error.message}) from None
    return Response(status_code=204)
