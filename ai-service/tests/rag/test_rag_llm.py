import pytest

from app.rag.llm import DEFAULT_FAKE_RESPONSE, FakeLLM, LLMProvider


def test_fake_llm_satisfies_interface() -> None:
    assert isinstance(FakeLLM(), LLMProvider)
    assert FakeLLM().model_id == "fake-llm-v1"


def test_fake_llm_is_deterministic_and_records_calls() -> None:
    llm = FakeLLM()
    assert llm.generate("What is the refund period?") == DEFAULT_FAKE_RESPONSE
    assert llm.generate("What is the refund period?", system="Use sources only.") == DEFAULT_FAKE_RESPONSE
    assert llm.calls == [
        ("What is the refund period?", None),
        ("What is the refund period?", "Use sources only."),
    ]


def test_fake_llm_custom_response() -> None:
    assert FakeLLM(response="Net 30 [contract.pdf, p.2]").generate("terms?") == "Net 30 [contract.pdf, p.2]"


@pytest.mark.parametrize("prompt", ["", "   ", "\n"])
def test_fake_llm_rejects_empty_prompt(prompt: str) -> None:
    llm = FakeLLM()
    with pytest.raises(ValueError):
        llm.generate(prompt)
    assert llm.calls == []


def test_fake_llm_instances_do_not_share_call_history() -> None:
    first, second = FakeLLM(), FakeLLM()
    first.generate("hello")
    assert second.calls == []
