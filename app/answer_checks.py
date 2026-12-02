"""
app/answer_checks.py
--------------------
Checks run on a student answer before (and alongside) AI grading.

* reject: empty, too short, or too long answers never reach the grader;
* invalid: text that is not meaningful (keyboard mashing, filler) is marked
  "not a valid answer" with a stated reason;
* off-topic: answers whose meaning is far from both the question and the
  reference are marked irrelevant without calling the LLM;
* copied: answers that repeat the reference (or another student's answer)
  almost word for word are flagged, scored 0 for originality, and sent to a
  teacher.

Every decision carries a human-readable reason, so nothing is silent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'+#.-]*")


class AnswerRejected(ValueError):
    """The answer cannot be graded at all (empty, too short, too long)."""


@dataclass
class ScreeningResult:
    invalid: bool = False
    invalid_reason: str = ""
    copied: bool = False
    copied_source: str = ""
    copy_overlap: float = 0.0
    copied_peer_id: Optional[str] = None  # teacher-only: which earlier answer it matches
    words: int = 0
    notes: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "invalid": self.invalid,
            "invalid_reason": self.invalid_reason,
            "copied": self.copied,
            "copied_source": self.copied_source,
            "copy_overlap": round(self.copy_overlap, 3),
            "copied_peer_id": self.copied_peer_id,
            "words": self.words,
            "notes": self.notes,
        }


def words_of(text: str) -> list:
    return _WORD.findall(text or "")


def validate_length(answer: str) -> None:
    """Raise AnswerRejected for answers that cannot be graded."""
    from config import get_settings

    settings = get_settings()
    text = (answer or "").strip()
    if not text:
        raise AnswerRejected("The answer is empty.")
    if len(text) > settings.max_answer_chars:
        raise AnswerRejected(
            f"The answer is too long ({len(text):,} characters; the limit is {settings.max_answer_chars:,})."
        )
    if len(words_of(text)) < settings.min_answer_words:
        raise AnswerRejected(
            f"The answer is too short to evaluate (at least {settings.min_answer_words} words are needed)."
        )


def looks_like_gibberish(text: str) -> tuple:
    """(True, reason) when the text is not meaningful language."""
    from utils.preprocessing import _stop_words  # noqa: F401  (ensures NLTK data is loaded)

    tokens = [t.lower().strip("'.-") for t in words_of(text)]
    tokens = [t for t in tokens if t]
    if len(tokens) < 4:
        return False, ""

    from nltk.corpus import wordnet


    def known(token: str) -> bool:
        if token in _stop_words or any(ch.isdigit() for ch in token):
            return True
        if len(token) <= 2:
            return True
        return bool(wordnet.synsets(token))

    known_ratio = sum(known(t) for t in tokens) / len(tokens)
    stop_ratio = sum(t in _stop_words for t in tokens) / len(tokens)
    no_vowel = sum(1 for t in tokens if len(t) > 3 and not re.search(r"[aeiouy]", t)) / len(tokens)
    if known_ratio < 0.5 or no_vowel > 0.3:
        return True, "Most of the words are not recognisable language."
    repeated = max(tokens.count(t) for t in set(tokens)) / len(tokens)
    if repeated > 0.5 and len(set(tokens)) <= 3:
        return True, "The answer repeats the same word."
    if stop_ratio == 0 and known_ratio < 0.7:
        return True, "The text does not form sentences."
    return False, ""


def _shingles(tokens: list, n: int = 3) -> set:
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def copy_overlap(answer: str, source: str) -> float:
    """Share of the answer's 3-word phrases that also appear in `source`."""
    a = _shingles([t.lower() for t in words_of(answer)])
    b = _shingles([t.lower() for t in words_of(source)])
    return len(a & b) / len(a) if a and b else 0.0


def peer_overlap(answer: str, other: str, reference: Optional[str]) -> float:
    """Shared 3-word phrases between two answers, ignoring phrases taken from the reference."""
    from_reference = _shingles([t.lower() for t in words_of(reference or "")])
    a = _shingles([t.lower() for t in words_of(answer)]) - from_reference
    b = _shingles([t.lower() for t in words_of(other)]) - from_reference
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def screen_answer(answer: str, reference: Optional[str] = None, peers: Optional[list] = None) -> ScreeningResult:
    """Run the checks that need no embeddings or LLM.

    `peers` is a list of (id, text) for other students' answers to the same question.
    """
    from config import get_settings

    settings = get_settings()
    result = ScreeningResult(words=len(words_of(answer)))
    gibberish, reason = looks_like_gibberish(answer)
    if gibberish:
        result.invalid, result.invalid_reason = True, reason
        return result
    if reference and result.words >= 15:
        overlap = copy_overlap(answer, reference)
        result.copy_overlap = overlap
        if overlap >= settings.copy_reference_threshold:
            result.copied = True
            result.copied_source = "the reference answer"
            result.notes.append(f"{overlap:.0%} of the answer's phrases appear in the reference answer.")
            return result
    if peers and result.words >= 15:
        best = max(((peer_id, peer_overlap(answer, text, reference)) for peer_id, text in peers
                    if len(words_of(text)) >= 15), key=lambda x: x[1], default=(None, 0.0))
        if best[1] >= settings.copy_check_phrase_overlap:
            result.copied, result.copied_source = True, "another student's answer"
            result.copy_overlap, result.copied_peer_id = best[1], best[0]
            result.notes.append(f"{best[1]:.0%} of its phrases match another student's answer.")
    return result
