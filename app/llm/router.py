"""
app/llm/router.py
-----------------
Chooses which LLM provider grades an answer, and how many times.

Rules:
  * A key supplied with the request is used only with its own provider
    (given explicitly, or detected from the key prefix). If that provider
    fails, the request fails: a user who brought a key expects it to be used.
  * Otherwise providers with a key configured in the environment are tried in
    `LLM_PROVIDER_ORDER`, moving to the next one on failure.
  * The chosen provider grades the answer `GRADING_SAMPLES` times in parallel;
    `SECOND_OPINION_PROVIDER` (if set and configured) adds one independent
    grading from another vendor. The gradings are merged by app.llm.consensus.
  * If no provider succeeds, the keyword fallback grades the answer (unless
    `ALLOW_RULE_BASED_FALLBACK=false`) and the result carries a warning.

Every attempt is recorded in `provider_attempts` so failures are visible
instead of silently swallowed.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Union

from app.llm.consensus import aggregate_evaluations, single_sample_consensus
from app.llm.prompts import EVALUATION_SYSTEM_PROMPT, build_evaluation_prompt
from app.llm.providers import PROVIDERS, ProviderError
from app.llm.rule_based import evaluate_with_rules
from config import get_settings

logger = logging.getLogger("ExplainGrade.llm")

FALLBACK_WARNING = (
    "Offline estimate: no AI provider was available, so this score comes from keyword overlap "
    "(ALLOW_RULE_BASED_FALLBACK=true). It is not an AI evaluation and must be checked by a teacher."
)


class LLMUnavailableError(RuntimeError):
    """No LLM could grade the answer and the keyword fallback is not allowed."""

    def __init__(self, message: str, attempts: Optional[list] = None, configured: bool = True) -> None:
        super().__init__(message)
        self.attempts = attempts or []
        self.configured = configured  # False: no provider key at all


def detect_provider_from_key(api_key: str) -> Optional[str]:
    """Best-effort vendor detection from an API key prefix."""
    key = (api_key or "").strip()
    if key.startswith("sk-ant-"):
        return "anthropic"
    if key.startswith("AIza"):
        return "gemini"
    if key.startswith("sk-"):
        return "openai"
    return None


def evaluate_with_llm(
    question: str,
    model_answer: str,
    student_answer: str,
    rubric: Optional[str] = None,
    retrieved_context: Optional[Union[list, str]] = None,
    api_key: Optional[str] = None,
    provider: Optional[str] = None,
    graded_examples: Optional[list] = None,
    samples: Optional[int] = None,
    *,
    key_points: Optional[list] = None,
    topic: Optional[str] = None,
    difficulty: Optional[str] = None,
    max_marks: Optional[float] = None,
    weights: Optional[dict] = None,
    relevance_warning: bool = False,
) -> dict:
    """Grade with the first working provider. See module docstring for rules."""
    from app.rubric import normalize_weights

    settings = get_settings()
    weights = normalize_weights(weights)
    samples = max(1, int(samples if samples is not None else settings.grading_samples))
    user_prompt = build_evaluation_prompt(
        question, model_answer, student_answer, rubric, retrieved_context, graded_examples,
        key_points=key_points, topic=topic, difficulty=difficulty, max_marks=max_marks,
        relevance_warning=relevance_warning,
    )

    candidates = _resolve_candidates(api_key, provider, settings)
    user_key = bool(api_key and api_key.strip())
    second_opinion = None if user_key else _second_opinion(settings, candidates)
    attempts: list = []

    for name, key in candidates:
        primary = PROVIDERS[name](key, settings)
        jobs = [primary] * samples
        if second_opinion and second_opinion[0] != name:
            jobs.append(PROVIDERS[second_opinion[0]](second_opinion[1], settings))

        successes = _run_parallel(jobs, user_prompt, attempts)
        if not any(p == name for p, _, _ in successes):
            continue  # every grading by this provider failed; try the next one

        result = aggregate_evaluations(successes, weights)
        result.update(method=name, model=primary.model, provider_attempts=attempts, warnings=[], weights=weights)
        return result

    if user_key:
        detail = attempts[-1]["error"] if attempts else "unknown error"
        raise LLMUnavailableError(f"The supplied API key could not be used: {detail}", attempts)

    if not settings.allow_rule_based_fallback:
        reason = "; ".join(f"{a['provider']}: {a['error']}" for a in attempts if a.get("error"))
        raise LLMUnavailableError(
            "AI evaluation is unavailable: "
            + (f"every provider failed ({reason})." if reason else
               "no LLM API key is configured. Set GEMINI_API_KEY, OPENAI_API_KEY or ANTHROPIC_API_KEY in .env.")
            + " No score was produced.",
            attempts,
            configured=bool(attempts),
        )

    logger.warning("Falling back to rule-based grading (attempts: %s)", attempts or "none")
    result = evaluate_with_rules(question, model_answer or "", student_answer, weights=weights,
                                 key_points=key_points)
    result.update(
        model=None,
        provider_attempts=attempts,
        warnings=[FALLBACK_WARNING],
        weights=weights,
        consensus=single_sample_consensus(result["score"]),
    )
    return result


def _run_parallel(jobs: list, user_prompt: str, attempts: list) -> list:
    """Run every grading job concurrently. Returns [(provider, model, evaluation)]."""

    def run(provider_obj):
        try:
            return provider_obj, provider_obj.evaluate(EVALUATION_SYSTEM_PROMPT, user_prompt), None
        except ProviderError as exc:
            return provider_obj, None, exc

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        outcomes = list(pool.map(run, jobs))

    successes = []
    for provider_obj, evaluation, error in outcomes:
        entry = {"provider": provider_obj.name, "model": provider_obj.model}
        if error is not None:
            logger.warning("LLM provider failed: %s", error)
            attempts.append({**entry, "status": "failed", "error": error.message})
        else:
            attempts.append({**entry, "status": "ok"})
            successes.append((provider_obj.name, provider_obj.model, evaluation))
    return successes


def _second_opinion(settings, candidates) -> Optional[tuple]:
    name = (settings.second_opinion_provider or "").strip().lower()
    if not name or name not in PROVIDERS:
        return None
    key = settings.api_key_for(name)
    return (name, key) if key else None


def _resolve_candidates(api_key, provider, settings) -> list:
    """Return [(provider_name, api_key), ...] in the order they should be tried."""
    provider = (provider or "").strip().lower() or None
    if provider and provider not in PROVIDERS:
        raise ValueError(f"Unknown LLM provider '{provider}'. Use one of: {', '.join(PROVIDERS)}.")

    if api_key and api_key.strip():
        name = provider or detect_provider_from_key(api_key)
        if not name:
            raise ValueError(
                "Could not tell which provider the API key belongs to. "
                "Pass 'provider' (gemini, openai or anthropic) with the key."
            )
        return [(name, api_key.strip())]

    order = [provider] if provider else settings.provider_order
    return [(name, settings.api_key_for(name)) for name in order if settings.api_key_for(name)]
