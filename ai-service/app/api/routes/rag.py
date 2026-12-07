import logging

from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_core_runtime, get_llm_provider, get_search_runtime
from app.core.settings import settings
from app.rag.embeddings.errors import EmbeddingProviderUnavailable
from app.rag.answering import AnswerError, AnswerService
from app.rag.llm import LLMProvider
from app.rag.runtime import CoreRuntime, SearchRuntime
from app.rag.store.vector_base import IncompatibleEmbeddingError
from app.schemas.rag import (
    AnswerRequest, AnswerResponse, CitationInfo, GenerationInfo, RetrievalInfo, SearchHit, SearchRequest,
    SearchResponse, SourceInfo,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rag", tags=["rag"])


def _unavailable() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={"code": "embedding_unavailable", "message": "The embedding provider is not available."},
    )


@router.post("/search", response_model=SearchResponse)
async def search_documents(
    request: SearchRequest,
    search: SearchRuntime = Depends(get_search_runtime),
    core: CoreRuntime = Depends(get_core_runtime),
) -> SearchResponse:
    """Retrieval only: ranked source passages with document name and page. No answer is generated."""
    top_k = request.top_k or settings.rag_top_k
    min_score = settings.rag_min_score if request.min_score is None else request.min_score
    try:
        results = await run_in_threadpool(
            lambda: search.retriever.search(request.query, core.principal, top_k=top_k, min_score=min_score)
        )
    except IncompatibleEmbeddingError:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "embedding_model_mismatch",
                "message": "The index was built with a different embedding model or dimension.",
            },
        ) from None
    except EmbeddingProviderUnavailable:
        raise _unavailable() from None
    return SearchResponse(
        query=request.query,
        embedding_model=search.embedder.model_id,
        top_k=top_k,
        min_score=min_score,
        results=[SearchHit(**vars(result)) for result in results],
    )


_ANSWER_ERRORS = {
    "llm_unavailable": (503, "The answer-generation provider is not available."),
    "llm_failed": (502, "The answer-generation provider failed to produce an answer."),
}


@router.post("/answer", response_model=AnswerResponse)
async def answer_question(
    request: AnswerRequest,
    search: SearchRuntime = Depends(get_search_runtime),
    core: CoreRuntime = Depends(get_core_runtime),
    llm: LLMProvider = Depends(get_llm_provider),
) -> AnswerResponse:
    """Answer from the indexed documents only, with verified citations.

    Retrieval happens first. If nothing relevant is found the model is not called at all.
    Whatever the model writes is checked against the retrieved chunks before it is returned.
    """
    top_k = request.top_k or settings.rag_top_k
    min_score = settings.rag_min_score if request.min_score is None else request.min_score
    service = AnswerService(
        search.retriever,
        llm,
        max_answer_chars=settings.rag_answer_max_chars,
        max_context_chars=settings.rag_answer_max_context_chars,
        max_sources=min(settings.rag_answer_max_sources, top_k),
        min_term_coverage=settings.rag_answer_min_term_coverage,
        min_vector_score=settings.rag_answer_min_vector_score,
    )
    try:
        result = await run_in_threadpool(lambda: service.answer(request.query, core.principal, top_k=top_k, min_score=min_score))
    except IncompatibleEmbeddingError:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "embedding_model_mismatch",
                "message": "The index was built with a different embedding model or dimension.",
            },
        ) from None
    except EmbeddingProviderUnavailable:
        raise _unavailable() from None
    except AnswerError as error:
        status_code, message = _ANSWER_ERRORS[error.code]
        raise HTTPException(status_code=status_code, detail={"code": error.code, "message": message}) from None
    return AnswerResponse(
        query=request.query,
        status=result.status,
        answer=result.answer,
        message=result.message,
        reason=result.reason,
        citations=[CitationInfo(**vars(c)) for c in result.citations],
        retrieval=RetrievalInfo(
            embedding_model=search.embedder.model_id,
            top_k=result.top_k,
            min_score=result.min_score,
            retrieved=result.retrieved_count,
            relevant=result.relevant_count,
            sources=[
                SourceInfo(
                    marker=s.marker,
                    document_name=s.result.document_name,
                    document_id=s.result.document_id,
                    page_number=s.result.page_number,
                    chunk_index=s.result.chunk_index,
                    score=s.result.score,
                    vector_score=s.result.vector_score,
                    keyword_score=s.result.keyword_score,
                    term_coverage=round(s.term_coverage, 3),
                )
                for s in result.sources
            ],
        ),
        generation=GenerationInfo(
            provider=result.provider_name,
            model=result.model_id,
            is_generative_ai=result.is_generative_ai,
            llm_called=result.llm_called,
            notice=result.notice,
        ),
    )
