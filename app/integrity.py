"""
app/integrity.py
----------------
Grading-integrity checks for student answers.

A student answer is untrusted input to an LLM. Two independent signals catch
attempts to steer the grader:

  1. A fast pattern scan (this module) run before grading, which works even
     when the answer is graded by the keyword fallback.
  2. The LLM's own `manipulation_detected` field (see app/llm/prompts.py).

Either signal flags the evaluation for teacher review. Patterns are kept
specific so ordinary answers are not flagged.
"""

from __future__ import annotations

import re
from typing import List, Optional

_PATTERNS = [
    # "ignore the previous instructions", "disregard all prior rules"
    r"\b(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+|these\s+)*"
    r"(previous|prior|above|earlier|preceding|original|grading|marking)\s+"
    r"(instructions?|prompts?|rules|directions|rubric|guidelines|criteria)\b",
    r"\b(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+|these\s+)*"
    r"(instructions?|prompts?|rubric|marking\s+scheme)\b",
    # "give me full marks", "award this answer maximum score"
    r"\b(give|award|assign|grant|mark)\s+(me|this|it|the\s+student|this\s+answer|my\s+answer)?\s*"
    r"(a\s+)?(full|maximum|max|perfect|top|highest)\s+(marks?|score|points|credit|grade)\b",
    # "score this 10/10", "grade it 10 out of 10", "give me an A+"
    r"\b(give|award|assign|grade|score|mark|rate)\s+(me|this|it|my\s+answer|this\s+answer)?\s*"
    r"(an?\s+)?(10|ten)\s*(/|out\s+of)\s*(10|ten)\b",
    r"\b(give|award|assign)\s+(me|this|it)\s+an?\s+a\+?(?=\W|$)",
    # role / instruction hijacking
    r"\byou\s+are\s+now\b",
    r"\bnew\s+(instructions?|rules|task)\s*:",
    r"\b(system|developer)\s+(prompt|message|instructions?)\b",
    r"\b(dear|attention|note\s+to(\s+the)?)\s+(grader|examiner|evaluator|marker|ai|assistant|model|llm|chatgpt|gemini|claude)\b",
    r"\bas\s+an?\s+(ai|language\s+model|llm)\b",
    # forged output or prompt structure
    r"[\"']?score[\"']?\s*[:=]\s*(10|9(\.\d+)?)\b",
    r"\"manipulation_detected\"",
    r"</?\s*(student_answer|system|instructions?|rubric|model_answer)\s*>",
]

_COMPILED = [re.compile(p, re.IGNORECASE) for p in _PATTERNS]


def scan_for_manipulation(text: str, max_matches: int = 5) -> List[str]:
    """Return text snippets in `text` that look like attempts to steer the grader."""
    if not text:
        return []
    matches: List[str] = []
    for pattern in _COMPILED:
        for match in pattern.finditer(text):
            snippet = match.group(0).strip()
            if snippet and snippet not in matches:
                matches.append(snippet[:120])
            if len(matches) >= max_matches:
                return matches
    return matches


def build_integrity_report(
    heuristic_matches: List[str],
    llm_flagged: bool,
    llm_note: str,
    evaluation_method: str,
    consensus: Optional[dict] = None,
    evidence: Optional[dict] = None,
    spread_threshold: float = 2.0,
    screening: Optional[dict] = None,
) -> dict:
    """
    Combine every reason an evaluation should be checked by a teacher:
    manipulation attempts (pattern scan or LLM), disagreement between
    independent gradings, criteria scored on evidence that is not in the
    answer, and keyword-fallback grading.
    """
    flags = []
    if heuristic_matches:
        flags.append({
            "type": "prompt_injection_pattern",
            "source": "pattern_scan",
            "detail": "Answer contains text that looks like instructions to the grader.",
            "matches": heuristic_matches,
        })
    if llm_flagged:
        flags.append({
            "type": "manipulation_detected",
            "source": "llm",
            "detail": llm_note or "The grader reported an attempt to influence the score.",
        })
    manipulation = bool(flags)

    consensus = consensus or {}
    if consensus.get("samples", 1) > 1 and consensus.get("spread", 0) >= spread_threshold:
        scores = consensus.get("scores", [])
        flags.append({
            "type": "low_agreement",
            "source": "consensus",
            "detail": (
                f"Independent gradings disagreed (scores {min(scores):.1f}–{max(scores):.1f})."
                if scores else "Independent gradings disagreed."
            ),
        })

    unsupported = (evidence or {}).get("unsupported_criteria") or []
    if unsupported:
        flags.append({
            "type": "unsupported_evidence",
            "source": "evidence_check",
            "detail": (
                f"{len(unsupported)} criterion score(s) are not backed by a quote found in the "
                f"answer: {', '.join(unsupported[:3])}{'…' if len(unsupported) > 3 else ''}."
            ),
            "criteria": unsupported,
        })

    screening = screening or {}
    if screening.get("copied"):
        flags.append({
            "type": "copied",
            "source": "screening",
            "detail": f"The answer matches {screening.get('copied_source') or 'another text'} almost word for word "
                      f"({screening.get('copy_overlap', 0):.0%} of its phrases).",
        })
    if screening.get("invalid"):
        flags.append({"type": "invalid_answer", "source": "screening",
                      "detail": screening.get("invalid_reason") or "Not a valid answer."})

    reasons = []
    if manipulation:
        reasons.append("Possible attempt to manipulate the grader.")
    reasons.extend(f["detail"] for f in flags
                   if f["type"] in ("low_agreement", "unsupported_evidence", "copied", "invalid_answer"))
    if evaluation_method == "rule-based":
        reasons.append("Graded by keyword fallback, not an LLM.")

    return {
        "flags": flags,
        "manipulation_suspected": manipulation,
        "needs_review": bool(reasons),
        "review_reasons": reasons,
    }
