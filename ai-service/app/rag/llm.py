import html
import re
from dataclasses import dataclass, field
from typing import ClassVar, Protocol, runtime_checkable


class LLMProviderUnavailable(RuntimeError):
    """The configured LLM cannot be used (not configured, blocked, unreachable or rejected the call).

    Messages are safe to log: they never contain prompts, answers, URLs or credentials.
    """


@runtime_checkable
class LLMProvider(Protocol):
    """Generates text from a prompt. Kept separate from embeddings so each can use a different vendor.

    Implementations must not log prompts, responses or credentials.
    Optional class attributes read by the answer layer: ``provider_name`` (str) and
    ``is_generative_ai`` (bool; False for test doubles that only imitate a model).
    """

    @property
    def model_id(self) -> str: ...

    def generate(self, prompt: str, *, system: str | None = None) -> str: ...


DEFAULT_FAKE_RESPONSE = "This is a deterministic FakeLLM response. No real model was used."


@dataclass
class FakeLLM:
    """Offline LLM for tests and demos. Returns a fixed response and records calls. Not an AI model."""

    provider_name: ClassVar[str] = "fake"
    is_generative_ai: ClassVar[bool] = False

    response: str = DEFAULT_FAKE_RESPONSE
    calls: list[tuple[str, str | None]] = field(default_factory=list)

    @property
    def model_id(self) -> str:
        return "fake-llm-v1"

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        if not prompt.strip():
            raise ValueError("prompt must not be empty.")
        self.calls.append((prompt, system))
        return self.response


_SOURCE_BLOCK = re.compile(r'<source id="(S\d+)"[^>]*>\n(.*?)\n</source>', re.DOTALL)
_QUESTION = re.compile(r"QUESTION\n(.*)\Z", re.DOTALL)
_WORDS = re.compile(r"\w+", re.UNICODE)
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass
class ExtractiveFakeLLM:
    """Deterministic demo stand-in that quotes the best-matching sentence of each source.

    It understands the prompt layout produced by the answer service, copies sentences
    verbatim and appends the matching [S#] markers. **It is not an AI model**: nothing is
    understood, paraphrased or generated. It exists so the full pipeline, citation
    validation included, can run offline without any API key.
    """

    provider_name: ClassVar[str] = "fake-extractive"
    is_generative_ai: ClassVar[bool] = False

    max_sources: int = 2
    calls: list[tuple[str, str | None]] = field(default_factory=list)

    @property
    def model_id(self) -> str:
        return "fake-extractive-v1"

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        if not prompt.strip():
            raise ValueError("prompt must not be empty.")
        self.calls.append((prompt, system))
        question = html.unescape(m.group(1)) if (m := _QUESTION.search(prompt)) else ""
        wanted = {w for w in _WORDS.findall(question.lower()) if len(w) > 3}
        parts: list[str] = []
        for source_id, body in _SOURCE_BLOCK.findall(prompt)[: self.max_sources]:
            sentences = [s.strip() for s in _SENTENCES.split(html.unescape(body)) if len(s.strip()) > 20]
            if not sentences:
                continue
            best = max(sentences, key=lambda s: len(wanted & set(_WORDS.findall(s.lower()))))
            parts.append(f"{best.rstrip('.')} [{source_id}].")
        return " ".join(parts) if parts else "INSUFFICIENT_CONTEXT"
