import numpy as np
import pytest

from app.calibration import (
    CalibrationError,
    active_calibration,
    apply_calibration,
    fit_by_family,
    fit_calibration,
    load_calibration,
    save_calibration,
)
from config import reset_settings


def _rows(n=20, seed=0, method="gemini"):
    """Truth follows a known rule the default 0.4/0.6 formula gets wrong."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        cos = float(rng.uniform(0.6, 0.95))
        llm = float(rng.uniform(1, 9))
        truth = float(np.clip(0.2 * 10 * cos + 0.9 * llm - 1.5, 0, 10))
        rows.append({
            "raw_cosine": cos,
            "similarity_score": round((cos ** 0.8) * 10, 2),
            "llm_score": llm,
            "truth": truth,
            "method": method,
        })
    return rows


def test_fit_recovers_relationship_and_beats_default():
    report = fit_calibration(_rows(), "llm", source="synthetic")
    assert report["n"] == 20
    assert report["coef"]["llm"] == pytest.approx(0.9, abs=0.1)
    assert report["mae_loo"] < report["mae_baseline"]
    assert report["improves"] is True


def test_too_few_rows_is_an_error():
    with pytest.raises(CalibrationError):
        fit_calibration(_rows(2), "llm")


def test_fit_by_family_separates_llm_and_keyword_grading():
    reports = fit_by_family(_rows(12) + _rows(12, seed=1, method="rule-based"), source="mixed")
    assert set(reports) == {"llm", "rule-based"}


def test_calibration_only_applies_when_it_improves_and_has_enough_data(monkeypatch):
    assert apply_calibration(0.8, 6.0, "gemini") is None  # nothing saved yet

    save_calibration({"llm": fit_calibration(_rows(), "llm", source="synthetic")})
    applied = apply_calibration(0.8, 6.0, "gemini")
    assert applied is not None
    assert applied["score"] == pytest.approx(0.2 * 8 + 0.9 * 6 - 1.5, abs=0.4)
    assert apply_calibration(0.8, 6.0, "rule-based") is None  # other family untouched

    monkeypatch.setenv("CALIBRATION_MIN_SAMPLES", "50")
    reset_settings()
    assert active_calibration("gemini") is None

    monkeypatch.setenv("CALIBRATION_MIN_SAMPLES", "10")
    monkeypatch.setenv("USE_CALIBRATION", "false")
    reset_settings()
    assert active_calibration("gemini") is None


def test_non_improving_calibration_is_never_applied():
    report = fit_calibration(_rows(), "llm")
    save_calibration({"llm": {**report, "improves": False}})
    assert load_calibration()["llm"]["improves"] is False
    assert apply_calibration(0.8, 6.0, "gemini") is None


def test_scoring_uses_calibration(recording_provider):
    from app.evaluator import evaluate_answer

    save_calibration({"llm": fit_calibration(_rows(), "llm", source="synthetic")})
    scores = evaluate_answer(
        "What is photosynthesis?",
        "Photosynthesis converts light energy, water and carbon dioxide into glucose and oxygen.",
        "Plants use sunlight, water and carbon dioxide to make glucose.",
        persist=False,
    )["scores"]

    assert scores["calibration"]["applied"] is True
    assert scores["calibration"]["n"] == 20
    assert scores["final_score"] != scores["calibration"]["uncalibrated_score"]
