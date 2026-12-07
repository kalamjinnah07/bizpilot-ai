import pytest
from pydantic import ValidationError

from app.core.settings import Settings


def test_rag_defaults_are_safe_and_offline() -> None:
    s = Settings(_env_file=None)
    assert s.rag_embedding_provider == "hash"
    assert s.rag_llm_provider == "fake"
    assert s.rag_allow_external_providers is False
    assert s.rag_max_upload_bytes == 10 * 1024 * 1024
    assert s.rag_max_pages == 200
    assert s.rag_chunk_overlap < s.rag_chunk_size


def test_rag_settings_read_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_TOP_K", "8")
    monkeypatch.setenv("RAG_CHUNK_SIZE", "500")
    monkeypatch.setenv("RAG_CHUNK_OVERLAP", "50")
    s = Settings()
    assert (s.rag_top_k, s.rag_chunk_size, s.rag_chunk_overlap) == (8, 500, 50)


def test_overlap_must_be_smaller_than_chunk_size(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_CHUNK_SIZE", "200")
    monkeypatch.setenv("RAG_CHUNK_OVERLAP", "200")
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("name", ["RAG_EMBEDDING_PROVIDER", "RAG_LLM_PROVIDER"])
def test_unimplemented_providers_are_rejected(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "openai")
    with pytest.raises(ValidationError):
        Settings()


def test_rag_package_does_not_import_sql_or_db() -> None:
    import ast
    import pathlib

    root = pathlib.Path(__file__).parents[2] / "app" / "rag"
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                assert not name.startswith(("app.sql", "app.db")), f"{path}: {name}"
