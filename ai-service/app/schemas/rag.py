from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IndexResponse(BaseModel):
    document_id: str
    status: Literal["indexed", "already_indexed"]
    page_count: int
    chunk_count: int
    embedding_model: str
    embedding_dimension: int


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)
    top_k: int | None = Field(default=None, ge=1, le=50)
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)


class SearchHit(BaseModel):
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    start_offset: int
    end_offset: int
    text: str
    score: float
    vector_score: float | None
    keyword_score: float | None
    vector_rank: int | None
    keyword_rank: int | None


class SearchResponse(BaseModel):
    query: str
    embedding_model: str
    top_k: int
    min_score: float
    results: list[SearchHit]


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)
    top_k: int | None = Field(default=None, ge=1, le=20)
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)


class CitationInfo(BaseModel):
    marker: str
    document_name: str
    document_id: str
    page_number: int
    chunk_index: int
    start_offset: int
    end_offset: int
    excerpt: str


class SourceInfo(BaseModel):
    marker: str
    document_name: str
    document_id: str
    page_number: int
    chunk_index: int
    score: float
    vector_score: float | None
    keyword_score: float | None
    term_coverage: float


class RetrievalInfo(BaseModel):
    embedding_model: str
    top_k: int
    min_score: float
    retrieved: int
    relevant: int
    sources: list[SourceInfo]


class GenerationInfo(BaseModel):
    provider: str
    model: str
    is_generative_ai: bool
    llm_called: bool
    notice: str | None = None


class AnswerResponse(BaseModel):
    query: str
    status: Literal["answered", "insufficient_context", "rejected"]
    answer: str | None
    message: str | None
    reason: str | None
    citations: list[CitationInfo]
    retrieval: RetrievalInfo
    generation: GenerationInfo
