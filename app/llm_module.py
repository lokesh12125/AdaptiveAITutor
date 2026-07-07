"""
app/llm_module.py
-----------------
LLM-based answer evaluation.
Primary: OpenAI GPT-3.5/4
Fallback: Rule-based semantic analysis (no API key required)
"""

import os
import re
import json
from typing import Optional, Union


# ─────────────────────────────────────────────
# Structured Prompt Builder
# ─────────────────────────────────────────────

EVALUATION_SYSTEM_PROMPT = """You are an expert academic evaluator. Your task is to evaluate a student's descriptive answer against a model answer for a given question and rubric.

Evaluate strictly and fairly. Return ONLY valid JSON with this exact structure:
{
  "score": <float between 0 and 10>,
  "criteria_scores": [
    {
      "criterion": "<rubric criterion name or summary>",
      "score": <float between 0 and 10>,
      "max_score": 10,
      "evidence": "<brief evidence from the student answer>",
      "reason": "<brief reason for this criterion score>"
    }
  ],
  "missing_concepts": [<list of key concepts missing from student answer>],
  "strengths": [<list of things the student got right>],
  "rubric_feedback": "<rubric-specific feedback string>",
  "feedback": "<detailed constructive feedback string>"
}

Scoring rubric:
- 9-10: Complete, accurate, well-explained, covers all key concepts
- 7-8: Good coverage, minor omissions or slight inaccuracies
- 5-6: Partial understanding, several missing concepts
- 3-4: Basic understanding, significant gaps
- 1-2: Minimal correct content, mostly wrong
- 0: Completely off-topic or blank

If a teacher rubric is provided, use it as the primary scoring authority. If no rubric is provided, use the model answer and general scoring bands above.
Do not award credit for statements that are unsupported, irrelevant, or contradicted by the model answer.
"""

DEFAULT_RUBRIC = """Use the model answer as the reference. Award credit for factual accuracy, completeness, use of key concepts, clarity, and relevance."""


def build_evaluation_prompt(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    retrieved_context: Optional[Union[list, str]] = None,
) -> str:
    """Build the user prompt for LLM evaluation."""
    rubric_text = rubric.strip() if rubric and rubric.strip() else DEFAULT_RUBRIC
    context_text = _format_retrieved_context(retrieved_context)

    return f"""Question: {question}

Model Answer (Reference): {model_answer}

Teacher Rubric:
{rubric_text}

Additional Retrieved Teacher Context:
{context_text}

Student Answer: {student_answer}

Evaluate the student's answer against the teacher rubric first, then the model answer and retrieved teacher context. Return ONLY the JSON response."""


# ─────────────────────────────────────────────
# OpenAI Evaluator
# ─────────────────────────────────────────────

def evaluate_with_openai(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    retrieved_context: Optional[Union[list, str]] = None,
    api_key: Optional[str] = None,
    model: str = "gpt-3.5-turbo",
) -> Optional[dict]:
    """
    Evaluate answer using OpenAI API.

    Returns dict with keys: score, missing_concepts, strengths, feedback
    Returns None on failure.
    """

    key = api_key or os.getenv("OPENAI_API_KEY", "")
    if not key:

        return None

    try:
        from openai import OpenAI
        client = OpenAI(api_key=key)

        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": EVALUATION_SYSTEM_PROMPT},
                {"role": "user", "content": build_evaluation_prompt(
                    question, model_answer, student_answer, rubric, retrieved_context
                )},
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
            max_tokens=900,
        )

        raw = response.choices[0].message.content.strip()
        # Strip markdown fences if present
        raw = re.sub(r"```json\s*|\s*```", "", raw).strip()
        result = json.loads(raw)
        return _validate_llm_result(result)

    except Exception as e:
        print(f"[LLM] OpenAI error: {e}")
        if api_key:
            # If the user explicitly provided a key, surface the error so they know it failed!
            raise RuntimeError(f"OpenAI API Error: {e}")
        return None


# ─────────────────────────────────────────────
# Primary: Google AI Studio (Gemini)
# ─────────────────────────────────────────────

def evaluate_with_gemini(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    retrieved_context: Optional[Union[list, str]] = None,
    api_key: Optional[str] = None,
) -> Optional[dict]:
    """Evaluate answer using Google Gemini API."""
    key = api_key or os.getenv("GEMINI_API_KEY", "")
    if not key:
        return None

    try:
        from google import genai
        from google.genai import types
        import re

        client = genai.Client(api_key=key)
        
        prompt = build_evaluation_prompt(
            question, model_answer, student_answer, rubric, retrieved_context
        )
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=EVALUATION_SYSTEM_PROMPT,
                temperature=0.3,
                response_mime_type="application/json"
            )
        )
        
        raw = response.text.strip()
        raw = re.sub(r"```json\s*|\s*```", "", raw).strip()
        result = json.loads(raw)
        return _validate_llm_result(result)

    except Exception as e:
        print(f"[LLM] Gemini error: {e}")
        if api_key:
            raise RuntimeError(f"Gemini API Error: {e}")
        return None


# ─────────────────────────────────────────────
# Fallback: Anthropic Claude via API (optional)
# ─────────────────────────────────────────────

def evaluate_with_anthropic(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    retrieved_context: Optional[Union[list, str]] = None,
    api_key: Optional[str] = None,
) -> Optional[dict]:
    """Fallback using Anthropic Claude API."""
    key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        return None

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=key)

        prompt = build_evaluation_prompt(
            question, model_answer, student_answer, rubric, retrieved_context
        )
        message = client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=900,
            system=EVALUATION_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text.strip()
        raw = re.sub(r"```json\s*|\s*```", "", raw).strip()
        result = json.loads(raw)
        return _validate_llm_result(result)
    except Exception as e:
        print(f"[LLM] Anthropic error: {e}")
        return None


# ─────────────────────────────────────────────
# Fallback: Rule-Based Evaluator
# ─────────────────────────────────────────────

def evaluate_with_rules(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
) -> dict:
    """
    Rule-based fallback evaluator using keyword overlap.
    No API key required. Less accurate but always available.
    """
    from utils.preprocessing import preprocess

    model_tokens = set(preprocess(model_answer).split())
    student_tokens = set(preprocess(student_answer).split())

    if not model_tokens:
        return _default_result("Model answer is empty.")

    overlap = model_tokens & student_tokens
    missing_tokens = model_tokens - student_tokens
    coverage = len(overlap) / len(model_tokens) if model_tokens else 0

    # Score based on coverage
    score = round(coverage * 10, 2)

    # Pick representative missing concepts (top 5 longest tokens)
    missing_concepts = sorted(list(missing_tokens), key=len, reverse=True)[:5]

    # Strengths: matched important tokens
    strengths_tokens = sorted(list(overlap), key=len, reverse=True)[:5]
    strengths = [f"Mentioned: {t}" for t in strengths_tokens] if strengths_tokens else ["Some relevant content present"]

    # Feedback
    if score >= 8:
        feedback = "Excellent answer! Covers most key concepts from the model answer."
    elif score >= 6:
        feedback = "Good answer with adequate coverage. Some concepts could be expanded."
    elif score >= 4:
        feedback = "Partial answer. Several important concepts from the model answer are missing."
    else:
        feedback = "Insufficient answer. Please review the topic and include key concepts."

    criteria_scores = _evaluate_rubric_with_rules(rubric, student_tokens)

    return {
        "score": score,
        "criteria_scores": criteria_scores,
        "missing_concepts": missing_concepts,
        "strengths": strengths,
        "rubric_feedback": _build_rule_based_rubric_feedback(criteria_scores),
        "feedback": feedback,
        "method": "rule-based",
    }


# ─────────────────────────────────────────────
# Main Entry Point
# ─────────────────────────────────────────────

def evaluate_with_llm(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    retrieved_context: Optional[Union[list, str]] = None,
    api_key: Optional[str] = None,
) -> dict:
    """
    Primary evaluation entry point.
    Tries Gemini → OpenAI → Anthropic → Rule-based fallback in order.

    Returns:
        dict with: score, missing_concepts, strengths, feedback, method
    """
    # Try Gemini first
    result = evaluate_with_gemini(
        question,
        model_answer,
        student_answer,
        rubric=rubric,
        retrieved_context=retrieved_context,
        api_key=api_key,
    )
    if result:
        result["method"] = "gemini"
        return result

    # Try OpenAI
    result = evaluate_with_openai(
        question,
        model_answer,
        student_answer,
        rubric=rubric,
        retrieved_context=retrieved_context,
        api_key=api_key,
    )
    if result:
        result["method"] = "openai"
        return result

    # Try Anthropic
    result = evaluate_with_anthropic(
        question,
        model_answer,
        student_answer,
        rubric=rubric,
        retrieved_context=retrieved_context,
    )
    if result:
        result["method"] = "anthropic"
        return result

    # Fallback to rule-based
    print("[LLM] Using rule-based fallback evaluator.")
    return evaluate_with_rules(question, model_answer, student_answer, rubric=rubric)


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _validate_llm_result(result: dict) -> dict:
    """Ensure all required keys exist with valid types."""
    validated = {
        "score": _to_float(result.get("score", 5.0), default=5.0),
        "criteria_scores": _validate_criteria_scores(result.get("criteria_scores", [])),
        "missing_concepts": list(result.get("missing_concepts", [])),
        "strengths": list(result.get("strengths", [])),
        "rubric_feedback": str(result.get("rubric_feedback", "")),
        "feedback": str(result.get("feedback", "No feedback provided.")),
    }
    # Clamp score to [0, 10]
    validated["score"] = max(0.0, min(10.0, validated["score"]))
    return validated


def _validate_criteria_scores(criteria_scores: list) -> list[dict]:
    validated = []
    if not isinstance(criteria_scores, list):
        return validated

    for criterion in criteria_scores:
        if not isinstance(criterion, dict):
            continue
        score = _to_float(criterion.get("score", 0.0), default=0.0)
        max_score = _to_float(criterion.get("max_score", 10.0), default=10.0)
        validated.append(
            {
                "criterion": str(criterion.get("criterion", "Criterion")),
                "score": max(0.0, min(10.0, score)),
                "max_score": max_score,
                "evidence": str(criterion.get("evidence", "")),
                "reason": str(criterion.get("reason", "")),
            }
        )

    return validated


def _to_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _format_retrieved_context(retrieved_context: Optional[Union[list, str]]) -> str:
    if not retrieved_context:
        return "None provided."
    if isinstance(retrieved_context, str):
        return retrieved_context.strip() or "None provided."

    formatted_items = []
    for index, item in enumerate(retrieved_context, start=1):
        if isinstance(item, dict):
            text = str(item.get("text", "")).strip()
            source = str(item.get("source", "unknown source"))
            if text:
                formatted_items.append(f"{index}. Source: {source}\n{text}")
        else:
            text = str(item).strip()
            if text:
                formatted_items.append(f"{index}. {text}")

    return "\n\n".join(formatted_items) if formatted_items else "None provided."


def _evaluate_rubric_with_rules(rubric: Optional[str], student_tokens: set[str]) -> list[dict]:
    if not rubric or not rubric.strip():
        return []

    criteria = _split_rubric_criteria(rubric)
    results = []
    for criterion in criteria:
        from utils.preprocessing import preprocess

        criterion_tokens = set(preprocess(criterion).split())
        meaningful_tokens = {token for token in criterion_tokens if len(token) > 3}
        if not meaningful_tokens:
            continue

        overlap = meaningful_tokens & student_tokens
        score = round((len(overlap) / len(meaningful_tokens)) * 10, 2)
        results.append(
            {
                "criterion": criterion,
                "score": score,
                "max_score": 10,
                "evidence": ", ".join(sorted(overlap)) if overlap else "No clear matching evidence.",
                "reason": "Estimated with keyword overlap because no LLM provider was available.",
            }
        )

    return results


def _split_rubric_criteria(rubric: str) -> list[str]:
    lines = [line.strip(" -\t") for line in rubric.splitlines() if line.strip(" -\t")]
    if len(lines) > 1:
        return lines

    parts = re.split(r"(?:\d+\s*[).]\s*)|(?:;\s*)", rubric)
    criteria = [part.strip() for part in parts if part.strip()]
    return criteria[:8]


def _build_rule_based_rubric_feedback(criteria_scores: list[dict]) -> str:
    if not criteria_scores:
        return ""

    lowest = min(criteria_scores, key=lambda item: item["score"])
    return f"Rubric criterion needing most improvement: {lowest['criterion']}"


def _default_result(reason: str = "") -> dict:
    return {
        "score": 0.0,
        "missing_concepts": [],
        "strengths": [],
        "feedback": f"Could not evaluate. {reason}",
        "method": "default",
    }


if __name__ == "__main__":
    q = "What is photosynthesis?"
    ma = "Photosynthesis converts light energy into glucose using CO2, water, and chlorophyll."
    sa = "Plants make food using sunlight."
    result = evaluate_with_llm(q, ma, sa)
    print(result)
