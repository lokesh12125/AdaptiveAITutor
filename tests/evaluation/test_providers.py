"""Provider request/response handling, with the vendor SDK clients mocked out."""

import json
from types import SimpleNamespace

import pytest

from app.llm.providers import AnthropicProvider, GeminiProvider, OpenAIProvider, ProviderError
from app.llm.schema import EVALUATION_JSON_SCHEMA, GeminiEvaluationSchema
from config import Settings
from tests.conftest import VALID_LLM_JSON

REPLY = json.dumps(VALID_LLM_JSON)


def _settings(**overrides):
    return Settings(_env_file=None, **overrides)


# ── Anthropic ────────────────────────────────

class _FakeAnthropicMessages:
    def __init__(self, recorder, response):
        self.recorder, self.response = recorder, response

    def create(self, **kwargs):
        self.recorder.append(kwargs)
        return self.response


def _fake_anthropic(monkeypatch, stop_reason="end_turn", text=REPLY):
    import anthropic

    calls = {"beta": [], "plain": []}
    response = SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
    )

    class FakeClient:
        def __init__(self, **kwargs):
            calls["client"] = kwargs
            self.messages = _FakeAnthropicMessages(calls["plain"], response)
            self.beta = SimpleNamespace(messages=_FakeAnthropicMessages(calls["beta"], response))

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    return calls


def test_anthropic_uses_structured_output_and_refusal_fallback(monkeypatch):
    calls = _fake_anthropic(monkeypatch)
    provider = AnthropicProvider("sk-ant-test", _settings(anthropic_model="claude-opus-5-5"))

    result = provider.evaluate("system prompt", "user prompt")

    assert result.criteria.correctness.score == 7.5
    assert calls["plain"] == []
    request = calls["beta"][0]
    assert request["model"] == "claude-opus-5-5"
    assert request["fallbacks"] == "default"
    assert request["betas"] == ["server-side-fallback-2026-07-01"]
    assert request["output_config"]["format"] == {"type": "json_schema", "schema": EVALUATION_JSON_SCHEMA}
    assert request["output_config"]["effort"] == "medium"
    assert "temperature" not in request
    assert request["system"] == "system prompt"
    assert calls["client"]["api_key"] == "sk-ant-test"


def test_anthropic_other_models_use_plain_endpoint(monkeypatch):
    calls = _fake_anthropic(monkeypatch)
    AnthropicProvider("sk-ant-test", _settings(anthropic_model="claude-haiku-5-5")).evaluate("s", "u")
    assert calls["beta"] == [] and len(calls["plain"]) == 1
    assert "fallbacks" not in calls["plain"][0]


@pytest.mark.parametrize("stop_reason, message", [("refusal", "declined"), ("max_tokens", "truncated")])
def test_anthropic_refusal_and_truncation_raise(monkeypatch, stop_reason, message):
    _fake_anthropic(monkeypatch, stop_reason=stop_reason)
    with pytest.raises(ProviderError, match=message):
        AnthropicProvider("sk-ant-test", _settings()).evaluate("s", "u")


# ── OpenAI ───────────────────────────────────

def _fake_openai(monkeypatch, finish_reason="stop", content=REPLY, refusal=None):
    import openai

    calls = []
    response = SimpleNamespace(choices=[SimpleNamespace(
        finish_reason=finish_reason,
        message=SimpleNamespace(content=content, refusal=refusal),
    )])

    class FakeClient:
        def __init__(self, **kwargs):
            create = lambda **kw: (calls.append(kw), response)[1]
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    return calls


def test_openai_uses_strict_json_schema(monkeypatch):
    calls = _fake_openai(monkeypatch)
    result = OpenAIProvider("sk-test", _settings(openai_model="gpt-4o-mini", llm_temperature=0.2)).evaluate("s", "u")

    assert result.strengths == ["Mentions sunlight"]
    request = calls[0]
    assert request["response_format"]["type"] == "json_schema"
    assert request["response_format"]["json_schema"]["strict"] is True
    assert request["response_format"]["json_schema"]["schema"] is EVALUATION_JSON_SCHEMA
    assert request["temperature"] == 0.2
    assert request["messages"][0] == {"role": "system", "content": "s"}


def test_openai_temperature_can_be_omitted(monkeypatch):
    calls = _fake_openai(monkeypatch)
    OpenAIProvider("sk-test", _settings(llm_temperature=None)).evaluate("s", "u")
    assert "temperature" not in calls[0]


def test_openai_truncation_and_refusal_raise(monkeypatch):
    _fake_openai(monkeypatch, finish_reason="length")
    with pytest.raises(ProviderError, match="truncated"):
        OpenAIProvider("sk-test", _settings()).evaluate("s", "u")

    _fake_openai(monkeypatch, refusal="cannot help")
    with pytest.raises(ProviderError, match="declined"):
        OpenAIProvider("sk-test", _settings()).evaluate("s", "u")


# ── Gemini ───────────────────────────────────

def test_gemini_requests_json_with_response_schema(monkeypatch):
    from google import genai
    from google.genai import types

    calls = []
    response = SimpleNamespace(
        text=REPLY,
        candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)],
    )

    class FakeClient:
        def __init__(self, **kwargs):
            calls.append(("client", kwargs))
            self.models = SimpleNamespace(
                generate_content=lambda **kw: (calls.append(("generate", kw)), response)[1]
            )

    monkeypatch.setattr(genai, "Client", FakeClient)
    result = GeminiProvider("AIza-test", _settings(gemini_model="gemini-2.5-flash")).evaluate("sys", "usr")

    assert result.criteria.correctness.score == 7.5
    request = calls[1][1]
    assert request["model"] == "gemini-2.5-flash"
    assert request["config"].response_mime_type == "application/json"
    assert request["config"].response_schema is GeminiEvaluationSchema
    assert request["config"].system_instruction == "sys"
