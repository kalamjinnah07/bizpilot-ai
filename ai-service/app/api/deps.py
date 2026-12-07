import logging
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException

from app.core.settings import settings
from app.rag.embeddings.errors import EmbeddingProviderUnavailable
from app.rag.embeddings.factory import build_embedding_provider
from app.rag.llm import LLMProvider, LLMProviderUnavailable
from app.rag.llm_factory import build_llm_provider
from app.rag.runtime import CoreRuntime, SearchRuntime, build_core_from_settings, build_search

logger = logging.getLogger(__name__)
SERVICE_ROOT = Path(__file__).resolve().parents[2]  # the ai-service directory


@lru_cache(maxsize=1)
def get_core_runtime() -> CoreRuntime:
    """Persistent SQLite storage and ingestion, shared by all requests. Needs no embedding model."""
    return build_core_from_settings(settings, SERVICE_ROOT)


@lru_cache(maxsize=1)
def _cached_search_runtime() -> SearchRuntime:
    core = get_core_runtime()
    return build_search(
        core,
        build_embedding_provider(settings, core.data_dir),
        top_k=settings.rag_top_k,
        min_score=settings.rag_min_score,
        rrf_k=settings.rag_rrf_k,
    )


def get_search_runtime() -> SearchRuntime:
    """Indexing and retrieval. A broken or missing embedding provider yields a safe 503 here only,
    so uploads and text inspection keep working."""
    try:
        return _cached_search_runtime()
    except EmbeddingProviderUnavailable as error:
        logger.warning("Embedding provider unavailable: %s", error)
        raise HTTPException(
            status_code=503,
            detail={"code": "embedding_unavailable", "message": "The embedding provider is not available."},
        ) from None


@lru_cache(maxsize=1)
def _cached_llm_provider() -> LLMProvider:
    return build_llm_provider(settings)


def get_llm_provider() -> LLMProvider:
    """The configured answer-generation provider. Misconfiguration yields a safe 503 on /rag/answer only."""
    try:
        return _cached_llm_provider()
    except LLMProviderUnavailable as error:
        logger.warning("LLM provider unavailable: %s", error)
        raise HTTPException(
            status_code=503,
            detail={"code": "llm_unavailable", "message": "The answer-generation provider is not available."},
        ) from None
