import logging

import pytest
from conftest import upload
from pdf_text import build_text_pdf

from app.api.deps import get_llm_provider
from app.core.settings import Settings
from app.main import app
from app.rag.llm import ExtractiveFakeLLM, FakeLLM, LLMProviderUnavailable

PAGES = [
    "Shipping terms: parcels are delivered within five business days.",
    "Refund policy: customers may request a refund within fourteen days of purchase.",
]
URL = "/api/v1/rag/answer"


@pytest.fixture
def client(rag_client):
    doc = upload(rag_client, build_text_pdf(PAGES), "handbook.pdf").json()
    assert rag_client.post(f"/api/v1/documents/{doc['document_id']}/index").status_code == 200
    app.dependency_overrides[get_llm_provider] = lambda: ExtractiveFakeLLM()
    rag_client.doc = doc
    return rag_client


def test_relevant_question_returns_cited_answer(client) -> None:
    response = client.post(URL, json={"query": "How many days for a refund?", "top_k": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered" and "fourteen days" in body["answer"]
    citation = body["citations"][0]
    assert citation["document_name"] == "handbook.pdf" and citation["document_id"] == client.doc["document_id"]
    assert citation["page_number"] == 2 and citation["chunk_index"] == body["retrieval"]["sources"][0]["chunk_index"]
    assert body["retrieval"]["relevant"] >= 1 and body["retrieval"]["sources"][0]["marker"] == "S1"
    gen = body["generation"]
    assert gen["provider"] == "fake-extractive" and gen["is_generative_ai"] is False
    assert gen["llm_called"] is True and gen["notice"]


def test_unrelated_question_is_insufficient_and_model_not_called(client) -> None:
    llm = FakeLLM("should never be used [S1]")
    calls = []
    llm.generate = lambda *a, **k: calls.append(1) or "x"
    app.dependency_overrides[get_llm_provider] = lambda: llm
    body = client.post(URL, json={"query": "What is the capital of France?"}).json()
    assert body["status"] == "insufficient_context" and body["answer"] is None and body["citations"] == []
    assert body["generation"]["llm_called"] is False and not calls


def test_empty_index_is_insufficient(rag_client) -> None:
    app.dependency_overrides[get_llm_provider] = lambda: ExtractiveFakeLLM()
    body = rag_client.post(URL, json={"query": "refund policy"}).json()
    assert body["status"] == "insufficient_context" and body["retrieval"]["retrieved"] == 0


def test_fabricated_citation_from_model_is_withheld(client) -> None:
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM("Refunds take 14 days [S7] (page 42, fake.pdf).")
    body = client.post(URL, json={"query": "How many days for a refund?"}).json()
    assert body["status"] == "rejected" and body["answer"] is None and body["citations"] == []
    assert body["reason"] == "invalid_citations" and "fake.pdf" not in str(body)


def test_citations_reference_only_retrieved_chunks(client) -> None:
    body = client.post(URL, json={"query": "How many days for a refund?"}).json()
    retrieved = {(s["document_id"], s["page_number"], s["chunk_index"]) for s in body["retrieval"]["sources"]}
    assert body["citations"]
    assert {(c["document_id"], c["page_number"], c["chunk_index"]) for c in body["citations"]} <= retrieved


def test_answer_is_deterministic(client) -> None:
    first = client.post(URL, json={"query": "How many days for a refund?"}).json()
    second = client.post(URL, json={"query": "How many days for a refund?"}).json()
    assert first == second


def test_provider_unavailable_is_a_safe_503(client, caplog) -> None:
    class Down:
        model_id = "x"

        def generate(self, prompt, *, system=None):
            raise LLMProviderUnavailable("http://localhost:11434 sk-secret")

    app.dependency_overrides[get_llm_provider] = lambda: Down()
    with caplog.at_level(logging.DEBUG):
        response = client.post(URL, json={"query": "How many days for a refund?"})
    assert response.status_code == 503 and response.json()["detail"]["code"] == "llm_unavailable"
    assert "sk-secret" not in response.text and "11434" not in response.text and "sk-secret" not in caplog.text


def test_unexpected_provider_failure_is_a_safe_502(client) -> None:
    class Broken:
        model_id = "x"

        def generate(self, prompt, *, system=None):
            raise RuntimeError(r"C:\secret\path boom")

    app.dependency_overrides[get_llm_provider] = lambda: Broken()
    response = client.post(URL, json={"query": "How many days for a refund?"})
    assert response.status_code == 502 and "secret" not in response.text and "boom" not in response.text


def test_misconfigured_real_provider_is_503_on_this_endpoint_only(client, monkeypatch) -> None:
    from app.api import deps

    app.dependency_overrides.pop(get_llm_provider, None)
    deps._cached_llm_provider.cache_clear()
    monkeypatch.setattr(deps, "settings", Settings(rag_llm_provider="openai_compatible"))
    try:
        response = client.post(URL, json={"query": "refund"})
        assert response.status_code == 503 and response.json()["detail"]["code"] == "llm_unavailable"
        assert client.post("/api/v1/rag/search", json={"query": "refund"}).status_code == 200
    finally:
        deps._cached_llm_provider.cache_clear()


@pytest.mark.parametrize("payload", [
    {}, {"query": ""}, {"query": "x" * 501}, {"query": "ok", "top_k": 0}, {"query": "ok", "top_k": 21},
    {"query": "ok", "min_score": 1.5}, {"query": "ok", "extra": 1}, {"query": 5}, {"query": "ok", "top_k": "many"},
])
def test_invalid_requests_are_422(client, payload) -> None:
    assert client.post(URL, json=payload).status_code == 422


def test_sql_like_input_is_just_text(client) -> None:
    body = client.post(URL, json={"query": "refund'; DROP TABLE chunks; --"}).json()
    assert body["status"] in {"answered", "insufficient_context", "rejected"}
    assert client.post(URL, json={"query": "refund"}).status_code == 200  # store still intact


def test_response_never_leaks_paths_or_secrets(client, tmp_path) -> None:
    text = client.post(URL, json={"query": "How many days for a refund?"}).text
    for forbidden in (str(tmp_path), "uploads", ".sqlite", "api_key", "password", "storage"):
        assert forbidden not in text


def test_answer_limit_setting_is_enforced(client) -> None:
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM("Refund [S1] " + "word " * 200)
    from app.api.routes import rag as route

    original = route.settings
    route.settings = Settings(rag_answer_max_chars=100)
    try:
        body = client.post(URL, json={"query": "How many days for a refund?"}).json()
    finally:
        route.settings = original
    assert body["status"] == "rejected" and body["reason"] == "answer_too_long"
