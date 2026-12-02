import pytest

from app.evidence import verify_evidence

ANSWER = "Plants use  Sunlight, water and CO2 to make glucose.\nThey release “oxygen” as a by-product."


def _check(evidence, score=8.0, method="gemini", answer=ANSWER):
    criteria = [{"criterion": "C", "score": score, "evidence": evidence}]
    summary = verify_evidence(answer, criteria, method)
    return criteria[0], summary


@pytest.mark.parametrize(
    "quote, expected_text",
    [
        ("plants use sunlight", "Plants use  Sunlight"),               # case + spacing
        ('release "oxygen"', "release “oxygen"),                        # curly vs straight quotes
        ("“make glucose.”", "make glucose"),                             # wrapping quotes/punctuation
    ],
)
def test_exact_quotes_are_verified_and_mapped_to_original_text(quote, expected_text):
    criterion, summary = _check(quote)
    assert criterion["evidence_status"] == "verified"
    start, end = criterion["evidence_spans"][0]
    assert ANSWER[start:end] == expected_text
    assert summary["verification_rate"] == 1.0


def test_ellipsis_fragments_are_each_verified():
    criterion, _ = _check("Plants use sunlight ... make glucose")
    assert criterion["evidence_status"] == "verified"
    assert [ANSWER[a:b] for a, b in criterion["evidence_spans"]] == ["Plants use  Sunlight", "make glucose"]


def test_small_typos_are_approximate():
    criterion, _ = _check("They relase oxygen as a byproduct")
    assert criterion["evidence_status"] == "approximate"
    assert criterion["evidence_spans"]


def test_invented_quote_is_not_found_and_unsupported():
    criterion, summary = _check("chlorophyll absorbs light in the chloroplasts", score=9)
    assert criterion["evidence_status"] == "not_found"
    assert criterion["evidence_spans"] == []
    assert summary["unsupported_criteria"] == ["C"]
    assert summary["verification_rate"] == 0.0


def test_low_score_with_missing_quote_is_not_flagged():
    _, summary = _check("chlorophyll absorbs light", score=2)
    assert summary["unsupported_criteria"] == []


def test_high_score_without_any_quote_is_unsupported():
    criterion, summary = _check("", score=8)
    assert criterion["evidence_status"] == "none"
    assert summary["unsupported_criteria"] == ["C"]
    assert summary["verification_rate"] is None


def test_keyword_grading_is_not_checked():
    criterion, summary = _check("sunlight, glucose", method="rule-based")
    assert criterion["evidence_status"] == "keywords"
    assert summary["applicable"] is False and summary["unsupported_criteria"] == []
