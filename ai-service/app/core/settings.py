from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    service_name: str = "BizPilot AI Service"
    service_host: str = "127.0.0.1"
    service_port: int = Field(default=8001, ge=1, le=65535)
    log_level: Literal["critical", "error", "warning", "info", "debug"] = "info"
    db_host: str = "127.0.0.1"
    db_port: int = Field(default=3306, ge=1, le=65535)
    db_name: str = "bizpilot_ai"
    db_readonly_user: str = ""
    db_readonly_password: SecretStr = SecretStr("")
    db_connect_timeout: int = Field(default=5, ge=1, le=60)

    # RAG settings. Only local providers exist; nothing here is a secret.
    rag_data_dir: str = "data"
    rag_embedding_provider: Literal["hash", "fastembed"] = "hash"
    rag_embedding_dimension: int = Field(default=256, ge=8, le=4096)
    rag_llm_provider: Literal["fake", "openai_compatible"] = "fake"
    rag_allow_external_providers: bool = False
    rag_db_filename: str = Field(default="rag.sqlite3", pattern=r"^[A-Za-z0-9_.-]+$")
    rag_fastembed_model: str = "BAAI/bge-small-en-v1.5"
    rag_model_cache_dir: str = "models"  # relative paths are resolved inside RAG_DATA_DIR
    rag_allow_model_download: bool = False
    rag_rrf_k: int = Field(default=60, ge=1, le=1000)
    # Answer generation (Phase 3.4). The default provider is an offline, non-AI demo stand-in.
    rag_llm_base_url: str = ""  # e.g. http://127.0.0.1:11434/v1 for a local Ollama server
    rag_llm_model: str = ""
    rag_llm_api_key: SecretStr = SecretStr("")  # never logged or returned by the API
    rag_llm_timeout_seconds: int = Field(default=30, ge=1, le=300)
    rag_llm_max_tokens: int = Field(default=512, ge=16, le=4096)
    rag_answer_max_chars: int = Field(default=2000, ge=100, le=20000)
    rag_answer_max_context_chars: int = Field(default=6000, ge=500, le=50000)
    rag_answer_max_sources: int = Field(default=5, ge=1, le=10)
    rag_answer_min_term_coverage: float = Field(default=0.5, ge=0.0, le=1.0)
    rag_answer_min_vector_score: float = Field(default=0.6, ge=0.0, le=1.0)
    rag_max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1)
    rag_max_pages: int = Field(default=200, ge=1)
    rag_chunk_size: int = Field(default=1000, ge=100)
    rag_chunk_overlap: int = Field(default=150, ge=0)
    rag_top_k: int = Field(default=5, ge=1, le=50)
    rag_min_score: float = Field(default=0.1, ge=0.0, le=1.0)

    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore")

    @model_validator(mode="after")
    def _chunk_overlap_smaller_than_size(self) -> "Settings":
        if self.rag_chunk_overlap >= self.rag_chunk_size:
            raise ValueError("RAG_CHUNK_OVERLAP must be smaller than RAG_CHUNK_SIZE.")
        return self


settings = Settings()
