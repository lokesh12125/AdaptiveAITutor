"""
app/llm
-------
LLM grading layer: one provider interface (Gemini, OpenAI, Claude), a shared
structured-output schema, injection-resistant prompts, and a keyword fallback.
"""

from app.llm.prompts import EVALUATION_SYSTEM_PROMPT, build_evaluation_prompt, neutralize_tags
from app.llm.router import (
    FALLBACK_WARNING,
    LLMUnavailableError,
    detect_provider_from_key,
    evaluate_with_llm,
)
from app.llm.rule_based import evaluate_with_rules
from app.llm.schema import EVALUATION_JSON_SCHEMA, LLMEvaluation, LLMOutputError, parse_evaluation

__all__ = [
    "EVALUATION_JSON_SCHEMA",
    "EVALUATION_SYSTEM_PROMPT",
    "FALLBACK_WARNING",
    "LLMEvaluation",
    "LLMOutputError",
    "LLMUnavailableError",
    "build_evaluation_prompt",
    "detect_provider_from_key",
    "evaluate_with_llm",
    "evaluate_with_rules",
    "neutralize_tags",
    "parse_evaluation",
]
