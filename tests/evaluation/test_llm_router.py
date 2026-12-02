import pytest

from app.llm import FALLBACK_WARNING, LLMUnavailableError, detect_provider_from_key, evaluate_with_llm
from app.llm import router
from app.llm.providers import ProviderError
from config import reset_settings
from tests.conftest import VALID_LLM_JSON

ARGS = dict(
    question="What is photosynthesis?",
    model_answer="Plants convert light, water and CO2 into glucose and oxygen.",
    student_answer="Plants use sunlight to make glucose.",
)


@pytest.mark.parametrize(
    "key, expected",
    [("sk-ant-abc", "anthropic"), ("sk-proj-abc", "openai"), ("AIzaSyabc", "gemini"), ("xyz", None), ("", None)],
)
def test_detect_provider_from_key(key, expected):
    assert detect_provider_from_key(key) == expected


def test_no_keys_falls_back_to_rules_with_warning():
    result = evaluate_with_llm(**ARGS)
    assert result["method"] == "rule-based"
    assert result["warnings"] == [FALLBACK_WARNING]
    assert result["provider_attempts"] == []


def test_fallback_can_be_disabled(monkeypatch):
    monkeypatch.setenv("ALLOW_RULE_BASED_FALLBACK", "false")
    reset_settings()
    with pytest.raises(LLMUnavailableError):
        evaluate_with_llm(**ARGS)


def test_placeholder_keys_are_ignored(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    reset_settings()
    assert evaluate_with_llm(**ARGS)["method"] == "rule-based"


def _provider(provider_name, error=None, calls=None):
    class Fake:
        name = provider_name
        model = f"{provider_name}-model"

        def __init__(self, api_key, settings):
            self.api_key = api_key

        def evaluate(self, system_prompt, user_prompt):
            from app.llm.schema import LLMEvaluation

            if calls is not None:
                calls.append((provider_name, self.api_key))
            if error:
                raise ProviderError(provider_name, error)
            return LLMEvaluation.model_validate(VALID_LLM_JSON)

    return Fake


def test_failover_to_next_configured_provider(monkeypatch):
    calls = []
    monkeypatch.setitem(router.PROVIDERS, "gemini", _provider("gemini", error="quota exceeded", calls=calls))
    monkeypatch.setitem(router.PROVIDERS, "openai", _provider("openai", calls=calls))
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
    reset_settings()

    result = evaluate_with_llm(**ARGS)

    assert result["method"] == "openai"
    assert result["model"] == "openai-model"
    assert calls == [("gemini", "AIza-env"), ("openai", "sk-env")]
    assert [a["status"] for a in result["provider_attempts"]] == ["failed", "ok"]
    assert result["provider_attempts"][0]["error"] == "quota exceeded"


def test_provider_order_is_configurable(monkeypatch):
    calls = []
    monkeypatch.setitem(router.PROVIDERS, "gemini", _provider("gemini", calls=calls))
    monkeypatch.setitem(router.PROVIDERS, "anthropic", _provider("anthropic", calls=calls))
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-env")
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "anthropic,gemini")
    reset_settings()

    assert evaluate_with_llm(**ARGS)["method"] == "anthropic"
    assert calls == [("anthropic", "sk-ant-env")]


def test_user_key_is_used_only_with_its_provider(monkeypatch):
    calls = []
    monkeypatch.setitem(router.PROVIDERS, "gemini", _provider("gemini", calls=calls))
    monkeypatch.setitem(router.PROVIDERS, "openai", _provider("openai", error="invalid API key", calls=calls))
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env")  # must NOT be used as a fallback
    reset_settings()

    with pytest.raises(LLMUnavailableError, match="invalid API key"):
        evaluate_with_llm(**ARGS, api_key="sk-user-key")
    assert calls == [("openai", "sk-user-key")]


def test_unrecognised_user_key_needs_provider():
    with pytest.raises(ValueError, match="provider"):
        evaluate_with_llm(**ARGS, api_key="mystery-key")


def test_malformed_output_is_retried_once(monkeypatch):
    from app.llm.providers.base import LLMProvider

    import json

    from tests.conftest import make_llm_json

    replies = iter(["not json at all", json.dumps(make_llm_json(6.0))])

    class Flaky(LLMProvider):
        name = "gemini"
        model = "flaky"

        def _complete(self, system_prompt, user_prompt, spec=None):
            return next(replies)

        def _transcribe(self, image_bytes, mime_type, prompt):
            return ""

    monkeypatch.setitem(router.PROVIDERS, "gemini", Flaky)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env")
    reset_settings()

    assert evaluate_with_llm(**ARGS)["score"] == 6.0
