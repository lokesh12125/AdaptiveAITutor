"""
app/evidence.py
---------------
Checks that the evidence an LLM quotes for each rubric criterion really
appears in the student answer.

The grader is told to quote the student word for word. A quote that cannot be
found means the model may have invented support for its score, so those
criteria are marked, the evaluation's confidence drops, and high-scoring
criteria without real support send the evaluation to teacher review.

Each criterion gets:
  evidence_status: "verified"      exact match (ignoring case, spacing, quote style)
                   "approximate"   near match (small typos or edits)
                   "not_found"     quote is not in the answer
                   "none"          no quote given
                   "keywords"      keyword-fallback grading (nothing to verify)
  evidence_spans:  [[start, end], ...] character offsets into the student answer
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import List, Optional, Tuple

APPROXIMATE_THRESHOLD = 0.85
MIN_QUOTE_CHARS = 3
# A criterion scoring at least this much needs real quoted support.
SUPPORT_REQUIRED_SCORE = 5.0
# ...and a criterion this high with no quote at all is also unsupported.
NO_QUOTE_HIGH_SCORE = 7.0

_CHAR_MAP = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"',
    "–": "-", "—": "-", "−": "-",
    " ": " ", " ": " ", " ": " ",
}
_ELLIPSIS = re.compile(r"\s*(?:\.\.\.+|…)\s*")
_EDGE_CHARS = " \t\r\n\"'`.,;:!?()[]{}\u201c\u201d\u2018\u2019\u00ab\u00bb"


def verify_evidence(student_answer: str, criteria: list, method: str) -> dict:
    """
    Annotate `criteria` in place with evidence_status / evidence_spans and
    return a summary of the check.
    """
    if method == "rule-based":
        for criterion in criteria:
            criterion["evidence_status"] = "keywords"
            criterion["evidence_spans"] = []
        return _summary(applicable=False, criteria=criteria)

    norm_answer, index_map = _normalize_with_map(student_answer or "")
    for criterion in criteria:
        status, spans = _check_quote(str(criterion.get("evidence", "")), norm_answer, index_map)
        criterion["evidence_status"] = status
        criterion["evidence_spans"] = spans
    return _summary(applicable=True, criteria=criteria)


def _summary(applicable: bool, criteria: list) -> dict:
    counts = {"verified": 0, "approximate": 0, "not_found": 0, "none": 0}
    unsupported = []
    for criterion in criteria:
        status = criterion.get("evidence_status")
        if status in counts:
            counts[status] += 1
        score = float(criterion.get("score", 0) or 0)
        if not _needs_evidence(criterion):
            continue
        if applicable and (
            (status == "not_found" and score >= SUPPORT_REQUIRED_SCORE)
            or (status == "none" and score >= NO_QUOTE_HIGH_SCORE)
        ):
            unsupported.append(str(criterion.get("criterion", "Criterion")))

    quoted = counts["verified"] + counts["approximate"] + counts["not_found"]
    rate = (counts["verified"] + counts["approximate"]) / quoted if applicable and quoted else None
    return {
        "applicable": applicable,
        **counts,
        "verification_rate": round(rate, 3) if rate is not None else None,
        "unsupported_criteria": unsupported,
    }


def _needs_evidence(criterion: dict) -> bool:
    """Rubric criteria like clarity or relevance are judged on the whole answer, not a quote."""
    from app.rubric import CRITERIA_BY_KEY

    key = criterion.get("key")
    return CRITERIA_BY_KEY[key].needs_evidence if key in CRITERIA_BY_KEY else True


def _check_quote(quote: str, norm_answer: str, index_map: List[int]) -> Tuple[str, list]:
    fragments = [f for f in _ELLIPSIS.split(quote) if f.strip(_EDGE_CHARS)]
    if not fragments:
        return "none", []

    statuses, spans = [], []
    for fragment in fragments:
        norm_fragment, _ = _normalize_with_map(fragment.strip(_EDGE_CHARS))
        if len(norm_fragment) < MIN_QUOTE_CHARS:
            continue
        status, span = _find(norm_fragment, norm_answer)
        statuses.append(status)
        if span is not None:
            spans.append(_to_original(span, index_map))

    if not statuses:
        return "none", []
    if "not_found" in statuses:
        return "not_found", spans
    if "approximate" in statuses:
        return "approximate", spans
    return "verified", spans


def _find(fragment: str, answer: str) -> Tuple[str, Optional[Tuple[int, int]]]:
    position = answer.find(fragment)
    if position >= 0:
        return "verified", (position, position + len(fragment))

    matcher = SequenceMatcher(None, answer, fragment, autojunk=False)
    blocks = [b for b in matcher.get_matching_blocks() if b.size > 0]
    if not blocks:
        return "not_found", None
    matched = sum(b.size for b in blocks)
    start = blocks[0].a
    end = blocks[-1].a + blocks[-1].size
    window = end - start
    coverage = matched / len(fragment)
    if coverage >= APPROXIMATE_THRESHOLD and window <= len(fragment) * 1.3:
        return "approximate", (start, end)
    return "not_found", None


def _normalize_with_map(text: str) -> Tuple[str, List[int]]:
    """Lower-case, unify quote/dash characters, collapse whitespace.

    Returns the normalized string and, for each of its characters, the index
    of the original character it came from.
    """
    chars: List[str] = []
    index_map: List[int] = []
    previous_space = True
    for i, ch in enumerate(text):
        c = _CHAR_MAP.get(ch, ch).lower()
        if c.isspace():
            if previous_space:
                continue
            c, previous_space = " ", True
        else:
            previous_space = False
        chars.append(c)
        index_map.append(i)
    while chars and chars[-1] == " ":
        chars.pop()
        index_map.pop()
    return "".join(chars), index_map


def _to_original(span: Tuple[int, int], index_map: List[int]) -> List[int]:
    start, end = span
    return [index_map[start], index_map[end - 1] + 1]
