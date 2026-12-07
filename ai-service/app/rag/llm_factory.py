from app.core.settings import Settings
from app.rag.llm import ExtractiveFakeLLM, LLMProvider


def build_llm_provider(settings: Settings) -> LLMProvider:
    """Create the configured provider. The default is an offline stand-in that needs no key."""
    if settings.rag_llm_provider == "openai_compatible":
        from app.rag.llm_openai import OpenAICompatibleLLM

        return OpenAICompatibleLLM(
            settings.rag_llm_base_url,
            settings.rag_llm_model,
            api_key=settings.rag_llm_api_key,
            allow_external=settings.rag_allow_external_providers,
            timeout_seconds=settings.rag_llm_timeout_seconds,
            max_tokens=settings.rag_llm_max_tokens,
        )
    return ExtractiveFakeLLM()
