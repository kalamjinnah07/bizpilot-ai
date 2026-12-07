from pathlib import Path

from app.core.settings import Settings
from app.rag.embeddings.base import EmbeddingProvider
from app.rag.embeddings.hash_provider import HashEmbeddingProvider


def build_embedding_provider(settings: Settings, data_dir: Path) -> EmbeddingProvider:
    """Create the configured provider. The default ('hash') needs nothing external.

    FastEmbed is imported only when selected, so a missing or broken native runtime
    cannot affect the default configuration.
    """
    if settings.rag_embedding_provider == "fastembed":
        from app.rag.embeddings.fastembed_provider import FastEmbedProvider

        cache_dir = Path(settings.rag_model_cache_dir)
        if not cache_dir.is_absolute():
            cache_dir = data_dir / cache_dir
        return FastEmbedProvider(
            settings.rag_fastembed_model,
            cache_dir,
            allow_download=settings.rag_allow_model_download,
        )
    return HashEmbeddingProvider(settings.rag_embedding_dimension)
