import subprocess
import sys

import numpy as np
import pytest

from app.core.settings import Settings
from app.rag.embeddings import fastembed_provider as fp
from app.rag.embeddings.base import EmbeddingProvider
from app.rag.embeddings.errors import EmbeddingProviderUnavailable
from app.rag.embeddings.factory import build_embedding_provider
from app.rag.embeddings.fastembed_provider import FastEmbedProvider
from app.rag.embeddings.hash_provider import HashEmbeddingProvider


class FakeTextEmbedding:
    """Stands in for fastembed.TextEmbedding so the adapter is tested without the native runtime."""

    instances: list["FakeTextEmbedding"] = []
    fail_on_load = False

    def __init__(self, model_name: str, cache_dir=None, local_files_only: bool = False, **kwargs) -> None:
        if FakeTextEmbedding.fail_on_load:
            raise OSError("C:/secret/cache/path missing")
        self.model_name, self.cache_dir, self.local_files_only = model_name, cache_dir, local_files_only
        self.calls: list[tuple[str, object]] = []
        FakeTextEmbedding.instances.append(self)

    @classmethod
    def list_supported_models(cls):
        return [{"model": "fake/small", "dim": 4}, {"model": "fake/other", "dim": 8}]

    def passage_embed(self, texts, batch_size=32, **kwargs):
        self.calls.append(("passage", list(texts)))
        for i, _ in enumerate(texts):
            yield np.array([3.0, 4.0, 0.0, float(i)], dtype=np.float32) * 2  # unnormalised on purpose

    def query_embed(self, query, **kwargs):
        self.calls.append(("query", query))
        yield np.array([0.0, 0.0, 5.0, 0.0], dtype=np.float32)


@pytest.fixture(autouse=True)
def reset_fake():
    FakeTextEmbedding.instances = []
    FakeTextEmbedding.fail_on_load = False
    yield


def make(**kwargs) -> FastEmbedProvider:
    return FastEmbedProvider("fake/small", "cache-dir", probe=lambda: "", loader=FakeTextEmbedding, **kwargs)


def test_adapter_satisfies_embedding_interface() -> None:
    provider = make()
    assert isinstance(provider, EmbeddingProvider)
    assert provider.model_id == "fastembed:fake/small" and provider.dimension == 4


def test_documents_use_passage_embedding_and_are_normalised() -> None:
    vectors = make().embed_documents(["a", "b"])
    assert vectors.shape == (2, 4) and vectors.dtype == np.float32
    assert np.linalg.norm(vectors, axis=1) == pytest.approx([1.0, 1.0], abs=1e-5)
    assert FakeTextEmbedding.instances[0].calls == [("passage", ["a", "b"])]


def test_query_uses_query_embedding() -> None:
    vector = make().embed_query("what?")
    assert vector.shape == (4,) and vector == pytest.approx([0, 0, 1, 0])
    assert FakeTextEmbedding.instances[0].calls == [("query", "what?")]


def test_empty_input_does_not_load_the_model() -> None:
    assert make().embed_documents([]).shape == (0, 4)
    assert FakeTextEmbedding.instances == []


def test_model_loads_lazily_and_only_once() -> None:
    provider = make()
    assert FakeTextEmbedding.instances == []
    provider.embed_query("x")
    provider.embed_documents(["y"])
    assert len(FakeTextEmbedding.instances) == 1


@pytest.mark.parametrize(("allow", "local_only"), [(False, True), (True, False)])
def test_downloads_are_off_unless_explicitly_allowed(allow: bool, local_only: bool) -> None:
    make(allow_download=allow).embed_query("x")
    instance = FakeTextEmbedding.instances[0]
    assert instance.local_files_only is local_only and instance.cache_dir == "cache-dir"


def test_unknown_model_is_unavailable() -> None:
    with pytest.raises(EmbeddingProviderUnavailable, match="does not support"):
        FastEmbedProvider("no/such-model", None, probe=lambda: "", loader=FakeTextEmbedding)


def test_failed_runtime_probe_prevents_any_import() -> None:
    def never_called(*args, **kwargs):
        raise AssertionError("fastembed must not be imported when the probe fails")

    with pytest.raises(EmbeddingProviderUnavailable, match="unavailable"):
        FastEmbedProvider("fake/small", None, probe=lambda: "the onnxruntime package is missing", loader=never_called)


def test_model_load_failure_is_reported_without_leaking_paths() -> None:
    FakeTextEmbedding.fail_on_load = True
    provider = make()
    with pytest.raises(EmbeddingProviderUnavailable) as info:
        provider.embed_query("x")
    assert "secret" not in str(info.value) and "RAG_ALLOW_MODEL_DOWNLOAD" in str(info.value)


def test_unexpected_vector_size_is_rejected() -> None:
    class WrongSize(FakeTextEmbedding):
        def query_embed(self, query, **kwargs):
            yield np.ones(7, dtype=np.float32)

    provider = FastEmbedProvider("fake/small", None, probe=lambda: "", loader=WrongSize)
    with pytest.raises(EmbeddingProviderUnavailable):
        provider.embed_query("x")


# ---- the subprocess probe ---------------------------------------------------------------------


@pytest.fixture
def fresh_probe(monkeypatch):
    monkeypatch.setattr(fp, "_probe_result", None)


def fake_run(returncode=0, raises=None):
    def run(command, **kwargs):
        assert command[0] == sys.executable and command[1:] == ["-c", "import onnxruntime"]
        assert kwargs["timeout"] > 0 and kwargs["capture_output"] is True
        if raises:
            raise raises
        return subprocess.CompletedProcess(command, returncode)

    return run


def test_probe_reports_healthy_runtime(fresh_probe, monkeypatch) -> None:
    monkeypatch.setattr(fp.subprocess, "run", fake_run(0))
    assert fp.probe_onnxruntime() == ""


@pytest.mark.parametrize("code", [1, 139, 3221225477])
def test_probe_survives_a_crashing_runtime(fresh_probe, monkeypatch, code) -> None:
    monkeypatch.setattr(fp.subprocess, "run", fake_run(code))
    reason = fp.probe_onnxruntime()
    assert str(code) in reason and "onnxruntime" in reason


def test_probe_handles_timeouts_and_missing_interpreter(fresh_probe, monkeypatch) -> None:
    monkeypatch.setattr(fp.subprocess, "run", fake_run(raises=subprocess.TimeoutExpired("x", 1)))
    assert "TimeoutExpired" in fp.probe_onnxruntime()
    monkeypatch.setattr(fp, "_probe_result", None)
    monkeypatch.setattr(fp.subprocess, "run", fake_run(raises=FileNotFoundError()))
    assert "FileNotFoundError" in fp.probe_onnxruntime()


def test_probe_result_is_cached(fresh_probe, monkeypatch) -> None:
    calls = {"n": 0}

    def counting(command, **kwargs):
        calls["n"] += 1
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(fp.subprocess, "run", counting)
    fp.probe_onnxruntime()
    fp.probe_onnxruntime()
    assert calls["n"] == 1


def test_real_probe_never_crashes_this_process() -> None:
    assert isinstance(fp.probe_onnxruntime(), str)  # "" if onnxruntime works here, a reason if not


# ---- settings and factory ---------------------------------------------------------------------


def test_defaults_keep_fastembed_and_downloads_off() -> None:
    s = Settings(_env_file=None)
    assert s.rag_embedding_provider == "hash"
    assert s.rag_allow_model_download is False and s.rag_allow_external_providers is False
    assert s.rag_fastembed_model == "BAAI/bge-small-en-v1.5" and s.rag_rrf_k == 60


def test_factory_returns_the_hash_provider_by_default(tmp_path) -> None:
    provider = build_embedding_provider(Settings(_env_file=None), tmp_path)
    assert isinstance(provider, HashEmbeddingProvider) and provider.model_id == "hash-v1-256"


def test_factory_builds_fastembed_only_when_selected(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("RAG_EMBEDDING_PROVIDER", "fastembed")
    monkeypatch.setattr(fp, "_probe_result", "the onnxruntime package is missing")
    with pytest.raises(EmbeddingProviderUnavailable):
        build_embedding_provider(Settings(), tmp_path)


def test_factory_passes_cache_dir_and_download_flag(monkeypatch, tmp_path) -> None:
    captured = {}

    class Recorder:
        def __init__(self, model, cache_dir, allow_download):
            captured.update(model=model, cache_dir=cache_dir, allow=allow_download)

    monkeypatch.setattr(fp, "FastEmbedProvider", lambda model, cache_dir, allow_download: Recorder(model, cache_dir, allow_download))
    monkeypatch.setenv("RAG_EMBEDDING_PROVIDER", "fastembed")
    monkeypatch.setenv("RAG_ALLOW_MODEL_DOWNLOAD", "true")
    build_embedding_provider(Settings(), tmp_path)
    assert captured == {"model": "BAAI/bge-small-en-v1.5", "cache_dir": tmp_path / "models", "allow": True}


def test_invalid_settings_are_rejected(monkeypatch) -> None:
    from pydantic import ValidationError

    for name, value in (("RAG_RRF_K", "0"), ("RAG_DB_FILENAME", "../evil.db"), ("RAG_EMBEDDING_PROVIDER", "openai")):
        monkeypatch.setenv(name, value)
        with pytest.raises(ValidationError):
            Settings()
        monkeypatch.delenv(name)
