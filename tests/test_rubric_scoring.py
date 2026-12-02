import pytest

from app.answer_checks import AnswerRejected, copy_overlap, looks_like_gibberish, peer_overlap, validate_length
from app.rubric import (
    DEFAULT_WEIGHTS,
    RubricError,
    decide_verdict,
    normalize_weights,
    score_breakdown,
    weighted_total,
)

ALL = ("correctness", "completeness", "technical_depth", "relevance", "clarity", "examples", "originality")


def scores(value=7.0, **overrides):
    return {k: overrides.get(k, value) for k in ALL}


def test_default_weights_sum_to_100():
    assert sum(DEFAULT_WEIGHTS.values()) == 100
    assert DEFAULT_WEIGHTS["correctness"] == 30


def test_weighted_total_formula():
    s = scores(0, correctness=10)
    assert weighted_total(s, DEFAULT_WEIGHTS) == 3.0  # 30% of 10
    assert weighted_total(scores(8), DEFAULT_WEIGHTS) == 8.0


def test_normalize_weights():
    assert normalize_weights({"correctness": 1, "completeness": 1}) == {
        "correctness": 50.0, "completeness": 50.0, "technical_depth": 0.0, "relevance": 0.0,
        "clarity": 0.0, "examples": 0.0, "originality": 0.0}
    with pytest.raises(RubricError):
        normalize_weights({"speling": 10})
    with pytest.raises(RubricError):
        normalize_weights({"correctness": -1})
    with pytest.raises(RubricError):
        normalize_weights({"correctness": 0})


@pytest.mark.parametrize("s, kwargs, verdict", [
    (scores(9), {}, "correct"),
    (scores(7, completeness=3, correctness=8), {}, "incomplete"),
    (scores(6), {}, "partially_correct"),
    (scores(7, correctness=2), {}, "incorrect"),
    (scores(7, relevance=1), {}, "irrelevant"),
    (scores(7), {"off_topic": True}, "irrelevant"),
    (scores(7), {"invalid": True}, "invalid"),
    (scores(5, technical_depth=2, examples=1, completeness=3), {}, "generic"),
    (scores(9), {"copied": True}, "copied"),
])
def test_verdict_rules(s, kwargs, verdict):
    total = weighted_total(s, DEFAULT_WEIGHTS)
    assert decide_verdict(s, total, **kwargs)[0] == verdict


def test_llm_generic_verdict_needs_low_depth():
    assert decide_verdict(scores(6, technical_depth=3), 6.0, "generic")[0] == "generic"
    assert decide_verdict(scores(6, technical_depth=8), 6.0, "generic")[0] == "partially_correct"


def test_caps_stop_presentation_marks_for_wrong_answers():
    b = score_breakdown(scores(9, correctness=2, completeness=2, technical_depth=2), DEFAULT_WEIGHTS, 5)
    assert b["verdict"] == "incorrect"
    assert b["raw_total"] > 3 and b["total"] == 3.0 and b["cap"]["applied"]
    assert b["marks"] == 1.5


def test_breakdown_explains_the_total():
    b = score_breakdown(scores(8, examples=4), DEFAULT_WEIGHTS, 20)
    assert sum(r["contribution"] for r in b["criteria"]) == pytest.approx(b["raw_total"], abs=0.02)
    assert b["marks"] == pytest.approx(b["total"] * 2, abs=0.01)
    assert b["marks_rounded"] * 2 == round(b["marks_rounded"] * 2)  # half marks
    assert "Σ" in b["formula"]


def test_copied_sets_originality_to_zero():
    b = score_breakdown(scores(9), DEFAULT_WEIGHTS, 10, copied=True)
    assert next(r for r in b["criteria"] if r["key"] == "originality")["score"] == 0
    assert b["verdict"] == "copied"


def test_custom_weights_change_the_total():
    only_correctness = normalize_weights({"correctness": 1})
    assert score_breakdown(scores(5, correctness=9), only_correctness, 10)["total"] == 9.0


@pytest.mark.parametrize("text, problem", [
    ("", "empty"), ("   ", "empty"), ("two words", "too short"), ("x" * 9000, "too long"),
])
def test_length_validation(text, problem):
    with pytest.raises(AnswerRejected, match=problem):
        validate_length(text)


@pytest.mark.parametrize("text, expected", [
    ("asdkj qwelkj zxcmn lorem ipsum dolor sit amet blah blah", True),
    ("qwrt zxcv bnmk plkj hgfd", True),
    ("deadlock deadlock deadlock deadlock deadlock", True),
    ("Deadlock is when two processes wait for each other forever.", False),
    ("TCP uses a 3-way handshake (SYN, SYN-ACK, ACK) while UDP is connectionless.", False),
    ("Use a mutex: lock(m); x++; unlock(m); so one thread updates x at a time.", False),
    ("deadlock processes resource mutual exclusion hold wait preemption circular wait", False),
])
def test_gibberish_detection(text, expected):
    assert looks_like_gibberish(text)[0] is expected


def test_copy_and_peer_overlap():
    reference = "A deadlock is a state where processes are blocked forever waiting for each other's resources."
    assert copy_overlap(reference, reference) == 1.0
    assert copy_overlap("Processes get stuck because each one waits for another's lock.", reference) < 0.2
    a = "Each process grabs one lock and then politely waits for the other lock that never arrives today."
    assert peer_overlap(a, a + " Done.", reference) > 0.9
    # Phrases shared only because both quote the reference do not count.
    assert peer_overlap(reference + " Yes.", reference + " Indeed.", reference) == 0.0
