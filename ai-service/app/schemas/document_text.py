from typing import Literal

from pydantic import BaseModel

from app.schemas.documents import DocumentResponse


class PageInfo(BaseModel):
    page_number: int  # one-based
    status: Literal["ok", "needs_ocr", "error"]
    char_count: int
    chunk_count: int
    text: str | None = None


class ChunkInfo(BaseModel):
    document_id: str
    chunk_index: int
    page_number: int
    start_offset: int
    end_offset: int
    char_count: int
    text: str | None = None


class TextSummary(BaseModel):
    pages_total: int
    pages_with_text: int
    pages_needing_ocr: int
    pages_failed: int
    chunk_count: int
    ocr_performed: Literal[False] = False


class DocumentTextResponse(BaseModel):
    document: DocumentResponse
    summary: TextSummary
    chunk_size: int
    chunk_overlap: int
    pages: list[PageInfo]
    chunks: list[ChunkInfo]
