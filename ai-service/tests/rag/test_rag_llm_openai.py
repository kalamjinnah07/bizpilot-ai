import json
import logging

import httpx
import pytest
from pydantic import SecretStr

from app.core.settings import Settings
from app.rag.llm import ExtractiveFakeLLM, LLMProviderUnavailable
from app.rag.llm_factory import build_llm_provider
from app.rag.llm_openai import OpenAICompatibleLLM

URL = "http://localhost:11434/v1"
KEY = "sk-test-secret-key-123"


def make(handler, **kwargs) -> OpenAICompatibleLLM:
    kwargs.setdefault("api_key", KEY)
    return OpenAICompatibleLLM(URL, "local-model", transport=httpx.MockTransport(handler), **kwargs)


def ok(content="Hello [S1]"):
    return lambda request: httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_successful_call_sends_expected_payload() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return ok("Answer [S1]")(request)

    llm = make(handler)
    assert llm.generate("prompt", system="sys") == "Answer [S1]"
    assert seen["url"] == URL + "/chat/completions" and seen["auth"] == f"Bearer {KEY}"
    assert seen["body"]["temperature"] == 0 and seen["body"]["model"] == "local-model"
    assert [m["role"] for m in seen["body"]["messages"]] == ["system", "user"]
    assert llm.is_generative_ai and llm.model_id == "local-model"


def test_no_authorization_header_without_a_key() -> None:
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return ok()(request)

    make(handler, api_key="").generate("p")
    assert seen["auth"] is None


@pytest.mark.parametrize("url", ["", "ftp://localhost/v1", "localhost:11434", "http://"])
def test_invalid_base_url_is_refused(url) -> None:
    with pytest.raises(LLMProviderUnavailable):
        OpenAICompatibleLLM(url, "m")


def test_missing_model_is_refused() -> None:
    with pytest.raises(LLMProviderUnavailable):
        OpenAICompatibleLLM(URL, "  ")


def test_external_hosts_need_explicit_permission() -> None:
    with pytest.raises(LLMProviderUnavailable):
        OpenAICompatibleLLM("https://api.example.com/v1", "m", api_key=KEY)
    OpenAICompatibleLLM("https://api.example.com/v1", "m", api_key=KEY, allow_external=True)
    for local in ("http://127.0.0.1:8080/v1", "http://[::1]:8080/v1", "http://localhost/v1"):
        OpenAICompatibleLLM(local, "m")


@pytest.mark.parametrize("status", [401, 404, 429, 500, 503])
def test_http_errors_become_safe_unavailable_errors(status, caplog) -> None:
    llm = make(lambda r: httpx.Response(status, text=f"secret body {KEY}"))
    with caplog.at_level(logging.DEBUG), pytest.raises(LLMProviderUnavailable) as info:
        llm.generate("p")
    assert KEY not in str(info.value) and "localhost" not in str(info.value) and "secret body" not in str(info.value)
    assert KEY not in caplog.text and "secret body" not in caplog.text


def test_network_errors_are_safe(caplog) -> None:
    def boom(request):
        raise httpx.ConnectError(f"cannot connect to {request.url} with {KEY}")

    with caplog.at_level(logging.DEBUG), pytest.raises(LLMProviderUnavailable) as info:
        make(boom).generate("p")
    assert KEY not in str(info.value) and "localhost" not in str(info.value)
    assert KEY not in caplog.text and "11434" not in caplog.text


@pytest.mark.parametrize("payload", [{}, {"choices": []}, {"choices": [{}]}, {"choices": [{"message": {"content": None}}]},
                                     {"choices": [{"message": {"content": 5}}]}])
def test_malformed_responses_are_safe(payload) -> None:
    with pytest.raises(LLMProviderUnavailable):
        make(lambda r: httpx.Response(200, json=payload)).generate("p")


def test_non_json_response_is_safe() -> None:
    with pytest.raises(LLMProviderUnavailable):
        make(lambda r: httpx.Response(200, text="<html>")).generate("p")


def test_redirects_are_not_followed() -> None:
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://evil.example/steal"})

    with pytest.raises(LLMProviderUnavailable):
        make(handler).generate("p")
    assert len(calls) == 1


def test_empty_prompt_is_rejected() -> None:
    with pytest.raises(ValueError):
        make(ok()).generate("   ")


def test_repr_hides_endpoint_and_key() -> None:
    text = repr(make(ok()))
    assert KEY not in text and "11434" not in text and "localhost" not in text


def test_factory_defaults_to_the_offline_stand_in() -> None:
    provider = build_llm_provider(Settings())
    assert isinstance(provider, ExtractiveFakeLLM) and provider.is_generative_ai is False


def test_factory_builds_the_adapter_from_settings() -> None:
    settings = Settings(rag_llm_provider="openai_compatible", rag_llm_base_url=URL, rag_llm_model="m",
                        rag_llm_api_key=SecretStr(KEY))
    provider = build_llm_provider(settings)
    assert isinstance(provider, OpenAICompatibleLLM) and KEY not in repr(settings)


def test_factory_without_configuration_is_unavailable() -> None:
    with pytest.raises(LLMProviderUnavailable):
        build_llm_provider(Settings(rag_llm_provider="openai_compatible"))
