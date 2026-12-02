"""
experiments/calibrate.py
------------------------
Fit, inspect or clear the score calibration (see app/calibration.py).

    python -m experiments.calibrate --from-report experiments/output/benchmark-....json --save
    python -m experiments.calibrate --from-reviews --save
    python -m experiments.calibrate --show
    python -m experiments.calibrate --clear

A calibration is saved only if it beats the default formula in leave-one-out
cross-validation, and it is applied only once it was fitted on at least
CALIBRATION_MIN_SAMPLES answers.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def rows_from_report(path) -> list:
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    return [
        {
            "raw_cosine": row.get("raw_cosine"),
            "similarity_score": row.get("similarity"),
            "llm_score": row.get("llm"),
            "method": row.get("method"),
            "truth": row.get("truth"),
        }
        for row in report.get("rows", [])
        if not row.get("error")
    ]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Fit or inspect ExplainGrade-AI score calibration.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--from-report", help="Benchmark report JSON (experiments/benchmark.py output)")
    source.add_argument("--from-reviews", action="store_true", help="Teacher-reviewed evaluations in the database")
    source.add_argument("--show", action="store_true", help="Print saved calibrations")
    source.add_argument("--clear", action="store_true", help="Delete saved calibrations")
    parser.add_argument("--save", action="store_true", help="Save calibrations that improve on the default")
    args = parser.parse_args(argv)

    from app.calibration import (
        active_calibration,
        clear_calibration,
        fit_by_family,
        load_calibration,
        rows_from_reviews,
        save_calibration,
    )
    from config import get_settings

    settings = get_settings()
    if args.show:
        families = load_calibration()
        if not families:
            print("No calibration saved; the default formula is used.")
        for family, report in families.items():
            active = active_calibration("rule-based" if family == "rule-based" else "gemini") is not None
            print(json.dumps({**report, "in_use": active}, indent=2))
        return 0
    if args.clear:
        clear_calibration()
        print(f"Removed {settings.calibration_path}; the default formula is used.")
        return 0

    if args.from_reviews:
        from database.session import init_db

        init_db()
        rows, label = rows_from_reviews(), "teacher reviews"
    else:
        rows, label = rows_from_report(args.from_report), f"report {Path(args.from_report).name}"
    if not rows:
        print("No graded rows found.")
        return 1

    reports = fit_by_family(rows, source=f"{label} ({len(rows)})")
    for family, report in reports.items():
        if "error" in report:
            print(f"[{family}] {report['error']}")
            continue
        coef = report["coef"]
        print(
            f"[{family}] n={report['n']}  final = {coef['cosine_x10']:.3f}×(10·cosine) + "
            f"{coef['llm']:.3f}×llm + {coef['intercept']:.3f}\n"
            f"         MAE default {report['mae_baseline']:.3f} · in-sample {report['mae_in_sample']:.3f} · "
            f"leave-one-out {report['mae_loo']:.3f} → {'improves' if report['improves'] else 'no improvement'}"
        )

    if args.save:
        usable = {f: r for f, r in reports.items() if r.get("improves")}
        if usable:
            save_calibration(usable)
            print(f"Saved: {', '.join(usable)} → {settings.calibration_path}")
            small = [f for f, r in usable.items() if r["n"] < settings.calibration_min_samples]
            if small:
                print(f"Not applied yet (fewer than {settings.calibration_min_samples} examples): {', '.join(small)}")
        else:
            print("Nothing saved: no calibration beat the default formula.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
