import ipaddress
import logging
from urllib.parse import urlparse

import httpx
from pydantic import SecretStr

from app.rag.llm import LLMProviderUnavailable

logger = logging.getLogger(__name__)

_LOOPBACK_NAMES = {"localhost"}


def _is_loopback(host: str) -> bool:
    if host in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class OpenAICompatibleLLM:
    """Chat-completions client for any server speaking the OpenAI-style ``/chat/completions`` API.

    Covers hosted services as well as local servers (Ollama, LM Studio, vLLM). Nothing is
    assumed: base URL, model and key all come from configuration, and the key may be empty
    for local servers. Servers outside this machine are refused unless
    ``allow_external`` is true. The API key, URL, prompt and response are never logged and
    never appear in error messages.
    """

    provider_name = "openai_compatible"
    is_generative_ai = True

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: SecretStr | str = "",
        allow_external: bool = False,
        timeout_seconds: float = 30,
        max_tokens: int = 512,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        parsed = urlparse(base_url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise LLMProviderUnavailable("The LLM base URL is not configured or is not a valid http(s) URL.")
        if not model.strip():
            raise LLMProviderUnavailable("The LLM model name is not configured.")
        if not _is_loopback(parsed.hostname) and not allow_external:
            raise LLMProviderUnavailable(
                "The LLM server is not on this machine and RAG_ALLOW_EXTERNAL_PROVIDERS is false."
            )
        self._endpoint = base_url.strip().rstrip("/") + "/chat/completions"
        self._model = model.strip()
        self._api_key = api_key if isinstance(api_key, SecretStr) else SecretStr(api_key)
        self._max_tokens = max_tokens
        self._client = httpx.Client(timeout=timeout_seconds, transport=transport, follow_redirects=False)

    @property
    def model_id(self) -> str:
        return self._model

    def __repr__(self) -> str:  # keep the endpoint and key out of logs and tracebacks
        return f"OpenAICompatibleLLM(model={self._model!r})"

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        if not prompt.strip():
            raise ValueError("prompt must not be empty.")
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        headers = {"Content-Type": "application/json"}
        key = self._api_key.get_secret_value()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        try:
            response = self._client.post(
                self._endpoint,
                headers=headers,
                json={"model": self._model, "messages": messages, "temperature": 0, "max_tokens": self._max_tokens},
            )
        except httpx.HTTPError as error:  # never include str(error): it can contain the URL
            logger.warning("LLM request failed (%s)", type(error).__name__)
            raise LLMProviderUnavailable("The LLM server could not be reached.") from None
        if response.status_code != 200:
            logger.warning("LLM request rejected (HTTP %d)", response.status_code)
            raise LLMProviderUnavailable("The LLM server rejected the request.")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise LLMProviderUnavailable("The LLM server returned an unexpected response.") from None
        if not isinstance(content, str):
            raise LLMProviderUnavailable("The LLM server returned an unexpected response.")
        return content
