"""
app/rubric_generator.py
-----------------------
Drafts a marking rubric from a question and its model answer.

Teachers often have a model answer but no rubric, and rubric-based grading is
more consistent and more explainable. The draft is a starting point for the
teacher to edit; marks always add up to the question's maximum.

Uses the first configured LLM provider (structured output). Without one, a
simple draft is built from the model answer's sentences.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

logger = logging.getLogger("ExplainGrade.rubric")

RUBRIC_SYSTEM_PROMPT = """You are an experienced examiner. Write a marking rubric for a descriptive exam question, based on the teacher's model answer.

Rules:
- 3 to 6 criteria. Each criterion is one idea from the model answer that a marker can check independently in a student's answer.
- Give each criterion marks (whole or half marks) so that all marks add up exactly to the maximum marks given.
- Weight criteria by importance: the core idea of the answer earns the most.
- criterion: a short name (under 8 words). description: what a full-credit answer must show for this criterion, in one sentence.
- Do not add criteria for spelling, grammar, handwriting or length.
- Return the rubric through the required JSON schema."""


def generate_rubric(question: str, model_answer: str, max_marks: float = 10.0) -> dict:
    """
    Returns:
        {"rubric_text", "criteria": [{criterion, marks, description}], "method", "model", "warnings"}
    """
    from app.llm.providers import PROVIDERS, ProviderError
    from app.llm.schema import RUBRIC_SPEC
    from config import get_settings

    if not question.strip() or not model_answer.strip():
        raise ValueError("A question and a model answer are needed to draft a rubric.")
    max_marks = float(max_marks) if max_marks and max_marks > 0 else 10.0

    settings = get_settings()
    user_prompt = (
        f"<question>\n{question.strip()}\n</question>\n\n"
        f"<model_answer>\n{model_answer.strip()}\n</model_answer>\n\n"
        f"Maximum marks: {max_marks:g}"
    )
    errors = []
    for name in settings.provider_order:
        key = settings.api_key_for(name)
        if not key:
            continue
        provider = PROVIDERS[name](key, settings)
        try:
            rubric = provider.complete_structured(RUBRIC_SYSTEM_PROMPT, user_prompt, RUBRIC_SPEC)
        except ProviderError as exc:
            logger.warning("Rubric generation failed with %s: %s", name, exc)
            errors.append(f"{name}: {exc.message}")
            continue
        criteria = [c.model_dump() for c in rubric.criteria if c.criterion.strip()]
        if criteria:
            return _package(_normalize_marks(criteria, max_marks), name, provider.model, [])

    warnings = ["No LLM provider was available; this draft was built from the model answer's sentences. Edit it before use."]
    if errors:
        warnings.append("Provider errors: " + "; ".join(errors))
    return _package(_normalize_marks(_rule_based_criteria(model_answer), max_marks), "rule-based", None, warnings)


def _package(criteria: list, method: str, model: Optional[str], warnings: list) -> dict:
    return {
        "rubric_text": format_rubric(criteria),
        "criteria": criteria,
        "total_marks": round(sum(c["marks"] for c in criteria), 2),
        "method": method,
        "model": model,
        "warnings": warnings,
    }


def format_rubric(criteria: list) -> str:
    lines = []
    for c in criteria:
        description = f": {c['description'].strip()}" if c.get("description", "").strip() else ""
        lines.append(f"- {c['criterion'].strip()} ({c['marks']:g} marks){description}")
    return "\n".join(lines)


def _normalize_marks(criteria: list, max_marks: float) -> list:
    """Scale marks to sum to max_marks, rounded to half marks."""
    total = sum(max(0.0, float(c.get("marks", 0))) for c in criteria)
    if total <= 0:
        for c in criteria:
            c["marks"] = 1.0
        total = float(len(criteria))
    scaled = [dict(c, marks=round(float(c["marks"]) / total * max_marks * 2) / 2) for c in criteria]
    # Put any rounding difference on the highest-weighted criterion.
    difference = round(max_marks - sum(c["marks"] for c in scaled), 2)
    if difference and scaled:
        top = max(range(len(scaled)), key=lambda i: scaled[i]["marks"])
        scaled[top]["marks"] = round(scaled[top]["marks"] + difference, 2)
    return scaled


def _rule_based_criteria(model_answer: str) -> list:
    sentences = [s.strip() for s in re.split(r"(?<=[.;!?])\s+|\n+", model_answer) if len(s.strip().split()) >= 3]
    sentences = sentences[:6] or [model_answer.strip()]
    criteria = []
    for sentence in sentences:
        words = sentence.rstrip(".;!?").split()
        name = " ".join(words[:7]) + ("…" if len(words) > 7 else "")
        criteria.append({"criterion": name, "marks": 1.0, "description": f"States that {sentence.rstrip('.;!?')}."})
    return criteria


REFERENCE_SYSTEM_PROMPT = """You are an experienced technical interviewer preparing an answer key.
For the question given, write:
- model_answer: the answer a strong candidate would give, accurate and concise (at most 200 words), at the stated difficulty level. Use plain text; short bullet points are fine.
- key_points: 3 to 6 distinct points a full-credit answer must contain, each under 15 words.
Return them through the required JSON schema."""


class DraftUnavailable(RuntimeError):
    """No LLM provider could draft the reference answer."""


def draft_reference_answer(question: str, topic: Optional[str] = None, difficulty: Optional[str] = None) -> dict:
    """
    Draft a model answer and key points with the first working LLM provider.
    Raises DraftUnavailable rather than inventing content when none works.
    """
    from app.llm.providers import PROVIDERS, ProviderError
    from app.llm.schema import REFERENCE_SPEC
    from config import get_settings

    if not question or len(question.strip()) < 5:
        raise ValueError("Enter the question first.")
    settings = get_settings()
    user_prompt = (
        f"<question>\n{question.strip()}\n</question>\n"
        f"Topic: {topic or 'not specified'}\nDifficulty: {difficulty or 'medium'}"
    )
    errors = []
    for name in settings.provider_order:
        key = settings.api_key_for(name)
        if not key:
            continue
        provider = PROVIDERS[name](key, settings)
        try:
            draft = provider.complete_structured(REFERENCE_SYSTEM_PROMPT, user_prompt, REFERENCE_SPEC)
        except ProviderError as exc:
            errors.append(f"{name}: {exc.message}")
            continue
        points = [p.strip() for p in draft.key_points if p.strip()][:8]
        if draft.model_answer.strip():
            return {"model_answer": draft.model_answer.strip(), "key_points": points,
                    "method": name, "model": provider.model}
    raise DraftUnavailable(
        "AI drafting is unavailable: "
        + ("; ".join(errors) if errors else "no LLM API key is configured (set GEMINI_API_KEY in .env).")
    )
