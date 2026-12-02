"""
app/calibration.py
------------------
Learns how to turn raw signals into a final score from graded examples.

The default formula (0.4 × similarity + 0.6 × LLM) is a guess. With answers
whose correct score is known — a benchmark dataset or teacher-reviewed
evaluations — we can instead fit

    final = a × (10 × cosine) + b × llm_score + c

by ridge regression. Separate calibrations are kept for LLM grading and for
the keyword fallback, because their scores behave very differently.

A calibration is only used if leave-one-out cross-validation shows it beats
the default formula on the data it was fitted on, and it was fitted on at
least CALIBRATION_MIN_SAMPLES examples. Otherwise scoring is unchanged.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np

RIDGE_LAMBDA = 0.5
# Cross-validated MAE must beat the default formula by at least this much.
MIN_IMPROVEMENT = 0.05

_cache: dict = {"key": None, "data": None}
_lock = threading.Lock()


class CalibrationError(ValueError):
    """Not enough or unusable data to fit a calibration."""


def method_family(method: Optional[str]) -> str:
    return "rule-based" if method == "rule-based" else "llm"


# ─────────────────────────────────────────────
# Fitting
# ─────────────────────────────────────────────

def fit_calibration(rows: list, family: str, source: str = "unknown") -> dict:
    """
    Fit a calibration for one method family.

    Args:
        rows: dicts with raw_cosine, similarity_score, llm_score and truth (0-10).
        family: "llm" or "rule-based".
        source: free-text description of where the rows came from.

    Returns:
        Report dict (coefficients, MAE of the default formula, in-sample and
        leave-one-out MAE of the calibration, and whether it improves).
    """
    from app.scoring import compute_hybrid_score

    rows = [r for r in rows if _usable(r)]
    if len(rows) < 3:
        raise CalibrationError(f"Need at least 3 graded examples to fit; got {len(rows)}.")

    X = np.array([[10.0 * r["raw_cosine"], r["llm_score"], 1.0] for r in rows], dtype=float)
    y = np.array([r["truth"] for r in rows], dtype=float)
    baseline = np.array([compute_hybrid_score(r["similarity_score"], r["llm_score"]) for r in rows])

    weights = _ridge(X, y)
    in_sample = np.clip(X @ weights, 0.0, 10.0)

    loo = np.empty(len(rows))
    for i in range(len(rows)):
        mask = np.arange(len(rows)) != i
        loo[i] = float(np.clip(X[i] @ _ridge(X[mask], y[mask]), 0.0, 10.0))

    mae_baseline = float(np.mean(np.abs(baseline - y)))
    mae_loo = float(np.mean(np.abs(loo - y)))
    return {
        "family": family,
        "n": len(rows),
        "source": source,
        "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "coef": {
            "cosine_x10": round(float(weights[0]), 4),
            "llm": round(float(weights[1]), 4),
            "intercept": round(float(weights[2]), 4),
        },
        "mae_baseline": round(mae_baseline, 4),
        "mae_in_sample": round(float(np.mean(np.abs(in_sample - y))), 4),
        "mae_loo": round(mae_loo, 4),
        "improves": bool(mae_loo < mae_baseline - MIN_IMPROVEMENT),
    }


def fit_by_family(rows: list, source: str) -> dict:
    """Fit every method family present in `rows` (each row has a `method`)."""
    grouped: dict = {}
    for row in rows:
        grouped.setdefault(method_family(row.get("method")), []).append(row)
    reports = {}
    for family, family_rows in grouped.items():
        try:
            reports[family] = fit_calibration(family_rows, family, source)
        except CalibrationError as exc:
            reports[family] = {"family": family, "n": len(family_rows), "error": str(exc)}
    return reports


def _ridge(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    penalty = RIDGE_LAMBDA * np.diag([1.0, 1.0, 0.0])  # never penalise the intercept
    return np.linalg.solve(X.T @ X + penalty, X.T @ y)


def _usable(row: dict) -> bool:
    try:
        return all(row.get(k) is not None and np.isfinite(float(row[k]))
                   for k in ("raw_cosine", "similarity_score", "llm_score", "truth"))
    except (TypeError, ValueError):
        return False


# ─────────────────────────────────────────────
# Training data
# ─────────────────────────────────────────────

def rows_from_results(results: list) -> list:
    """Rows from evaluation results that carry `ground_truth_score` (0-10)."""
    rows = []
    for result in results:
        scores = result.get("scores") or {}
        if result.get("ground_truth_score") is None or not scores:
            continue
        rows.append({
            "raw_cosine": scores.get("raw_cosine_similarity"),
            "similarity_score": scores.get("similarity_score"),
            "llm_score": scores.get("llm_score"),
            "method": scores.get("evaluation_method"),
            "truth": float(result["ground_truth_score"]),
        })
    return rows


def rows_from_reviews() -> list:
    """Rows from evaluations a teacher has approved or corrected."""
    from database.repository import Repository

    return Repository.get_reviewed_rows()


# ─────────────────────────────────────────────
# Storage & application
# ─────────────────────────────────────────────

def _path() -> Path:
    from config import get_settings

    return Path(get_settings().calibration_path)


def load_calibration() -> dict:
    """Saved calibrations, keyed by family (cached until the file changes)."""
    path = _path()
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except FileNotFoundError:
        return {}
    with _lock:
        if _cache["key"] != key:
            try:
                _cache["data"] = json.loads(path.read_text(encoding="utf-8")).get("families", {})
            except (OSError, ValueError):
                _cache["data"] = {}
            _cache["key"] = key
        return dict(_cache["data"])


def save_calibration(reports: dict) -> dict:
    """Store fitted reports (those without errors), merged with existing ones."""
    families = load_calibration()
    for family, report in reports.items():
        if "coef" in report:
            families[family] = report
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({"version": 1, "families": families}, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return families


def clear_calibration(family: Optional[str] = None) -> None:
    path = _path()
    if family is None:
        if path.exists():
            path.unlink()
        return
    families = load_calibration()
    families.pop(family, None)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({"version": 1, "families": families}, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def active_calibration(method: Optional[str]) -> Optional[dict]:
    """The calibration that would be applied for this method, or None."""
    from config import get_settings

    settings = get_settings()
    if not settings.use_calibration:
        return None
    report = load_calibration().get(method_family(method))
    if not report or not report.get("improves") or report.get("n", 0) < settings.calibration_min_samples:
        return None
    return report


def apply_calibration(raw_cosine: float, llm_score: float, method: Optional[str]) -> Optional[dict]:
    """Calibrated final score, or None when no usable calibration exists."""
    report = active_calibration(method)
    if report is None:
        return None
    coef = report["coef"]
    value = coef["cosine_x10"] * 10.0 * float(raw_cosine) + coef["llm"] * float(llm_score) + coef["intercept"]
    return {
        "score": round(float(np.clip(value, 0.0, 10.0)), 2),
        "info": {
            "family": report["family"],
            "n": report["n"],
            "source": report.get("source"),
            "fitted_at": report.get("fitted_at"),
            "mae_loo": report.get("mae_loo"),
        },
    }
