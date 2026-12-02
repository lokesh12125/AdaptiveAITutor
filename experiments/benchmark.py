"""
experiments/benchmark.py
------------------------
Measure grading accuracy against human scores.

Runs the full evaluation pipeline over a graded dataset and reports MAE,
RMSE, Pearson, Spearman, QWK and within-one-point accuracy for the final
score and for each component, plus a per-record breakdown saved as JSON.

Datasets: JSON (list of objects) or CSV/TSV with one row per student answer.
Column names are matched flexibly:

    question        question
    model answer    model_answer | reference_answer | reference | desired_answer
    student answer  student_answer | answer | response
    human score     score | score_avg | grade | label | human_score
    maximum score   max_score  (or pass --max-score; default 10)

This covers the bundled data/dataset.json and common CSV exports of public
short-answer datasets such as the Mohler (Texas) dataset (desired_answer,
student_answer, score_avg on a 0-5 scale: use --max-score 5).

Usage:
    python -m experiments.benchmark data/dataset.json
    python -m experiments.benchmark mohler.csv --max-score 5 --limit 200 --samples 3
    python -m experiments.benchmark data/dataset.json --fit-calibration --save-calibration

Benchmark runs never write to the evaluations database.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_ALIASES = {
    "question": ("question", "question_text", "prompt"),
    "model_answer": ("model_answer", "reference_answer", "reference", "desired_answer", "ideal_answer"),
    "student_answer": ("student_answer", "answer", "response", "student_response"),
    "score": ("score", "score_avg", "human_score", "grade", "label", "gold_score"),
    "max_score": ("max_score", "maximum_score", "out_of"),
    "id": ("id", "record_id", "answer_id"),
}


class DatasetError(ValueError):
    pass


def load_records(path, max_score: Optional[float] = None) -> list:
    """Load a graded dataset and normalise every human score to 0-10."""
    path = Path(path)
    if not path.exists():
        raise DatasetError(f"Dataset not found: {path}")

    if path.suffix.lower() == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw = raw.get("records") or raw.get("data") or []
    elif path.suffix.lower() in (".csv", ".tsv"):
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        with open(path, newline="", encoding="utf-8-sig") as handle:
            raw = list(csv.DictReader(handle, delimiter=delimiter))
    else:
        raise DatasetError("Use a .json, .csv or .tsv dataset.")

    records = []
    for index, row in enumerate(raw, start=1):
        lowered = {str(k).strip().lower(): v for k, v in row.items()}
        record = {field: _pick(lowered, names) for field, names in _ALIASES.items()}
        if not all(str(record.get(f) or "").strip() for f in ("question", "model_answer", "student_answer")):
            continue
        if record["score"] in (None, ""):
            continue
        scale = float(max_score or record.get("max_score") or 10.0)
        human = float(record["score"])
        if not 0 <= human <= scale:
            raise DatasetError(f"Record {index}: score {human} is outside 0-{scale}. Check --max-score.")
        records.append({
            "id": record.get("id") or index,
            "question": str(record["question"]).strip(),
            "model_answer": str(record["model_answer"]).strip(),
            "student_answer": str(record["student_answer"]).strip(),
            "human_score": human,
            "max_score": scale,
            "score": round(human / scale * 10.0, 4),  # ground truth on 0-10
        })
    if not records:
        raise DatasetError("No usable records (need question, model answer, student answer and score).")
    return records


def _pick(row: dict, names: tuple):
    for name in names:
        if name in row and row[name] not in (None, ""):
            return row[name]
    return None


def run_benchmark(
    records: list,
    samples: Optional[int] = None,
    provider: Optional[str] = None,
    collection: Optional[str] = None,
    progress: bool = True,
) -> list:
    """Evaluate every record (no database writes). Returns pipeline results."""
    from app.evaluator import evaluate_answer

    results = []
    for i, record in enumerate(records, start=1):
        if progress:
            print(f"  [{i}/{len(records)}] {record['question'][:60]}", file=sys.stderr)
        result = evaluate_answer(
            record["question"],
            record["model_answer"],
            record["student_answer"],
            collection=collection,
            provider=provider,
            persist=False,
            samples=samples,
        )
        result["id"] = record["id"]
        result["ground_truth_score"] = record["score"]
        results.append(result)
    return results


def summarize(results: list, records: list, config: dict) -> dict:
    from experiments.evaluation_metrics import compute_all_metrics

    rows = []
    for result, record in zip(results, records):
        scores = result.get("scores") or {}
        consensus = (result.get("llm") or {}).get("consensus") or {}
        rows.append({
            "id": record["id"],
            "truth": record["score"],
            "final": scores.get("final_score"),
            "llm": scores.get("llm_score"),
            "similarity": scores.get("similarity_score"),
            "raw_cosine": scores.get("raw_cosine_similarity"),
            "method": scores.get("evaluation_method"),
            "confidence": scores.get("confidence_score"),
            "spread": consensus.get("spread"),
            "needs_review": (result.get("integrity") or {}).get("needs_review"),
            "error": result.get("error"),
        })
    methods = sorted({r["method"] for r in rows if r["method"]})
    return {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": config,
        "methods": methods,
        "errors": sum(1 for r in rows if r["error"]),
        "metrics": compute_all_metrics(results),
        "rows": rows,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark ExplainGrade-AI against human scores.")
    parser.add_argument("dataset", help="Path to a .json, .csv or .tsv graded dataset")
    parser.add_argument("--max-score", type=float, default=None, help="Scale of the human scores (default: per record, else 10)")
    parser.add_argument("--limit", type=int, default=None, help="Evaluate only the first N records")
    parser.add_argument("--samples", type=int, default=None, help="Gradings per answer (default: GRADING_SAMPLES)")
    parser.add_argument("--provider", choices=["gemini", "openai", "anthropic"], default=None)
    parser.add_argument("--collection", default=None, help="Reference-document collection to use")
    parser.add_argument("--out", default=None, help="Where to write the JSON report")
    parser.add_argument("--fit-calibration", action="store_true", help="Fit score calibration on the results")
    parser.add_argument("--save-calibration", action="store_true", help="Save calibrations that beat the default formula")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING)
    from config import get_settings
    from database.session import init_db

    init_db()
    settings = get_settings()
    records = load_records(args.dataset, max_score=args.max_score)[: args.limit]
    config = {
        "dataset": str(args.dataset),
        "records": len(records),
        "samples": args.samples or settings.grading_samples,
        "provider": args.provider or "auto",
        "provider_order": settings.provider_order,
        "weights": dict(zip(("similarity", "llm"), settings.scoring_weights)),
        "embedding_model": settings.embedding_model,
    }

    print(f"Benchmarking {len(records)} records from {args.dataset} ...", file=sys.stderr)
    started = time.perf_counter()
    results = run_benchmark(records, samples=args.samples, provider=args.provider, collection=args.collection)
    report = summarize(results, records, config)
    report["duration_s"] = round(time.perf_counter() - started, 1)

    from experiments.evaluation_metrics import print_metrics_table

    print_metrics_table(report["metrics"])
    print(f"Grading methods used: {', '.join(report['methods']) or 'none'} · errors: {report['errors']}")
    if "rule-based" in report["methods"]:
        print("Note: keyword-fallback grading was used. Configure an LLM API key to benchmark LLM grading.")

    if args.fit_calibration:
        from app.calibration import fit_by_family, rows_from_results, save_calibration

        calibration = fit_by_family(rows_from_results(results), source=f"benchmark {Path(args.dataset).name} ({len(records)})")
        report["calibration"] = calibration
        for family, fit in calibration.items():
            if "error" in fit:
                print(f"Calibration [{family}]: {fit['error']}")
                continue
            print(
                f"Calibration [{family}]: MAE {fit['mae_baseline']:.3f} (default formula) → "
                f"{fit['mae_loo']:.3f} (leave-one-out) on {fit['n']} records · "
                f"{'improves' if fit['improves'] else 'no improvement'}"
            )
        if args.save_calibration:
            usable = {f: r for f, r in calibration.items() if r.get("improves")}
            if usable:
                save_calibration(usable)
                print(f"Saved calibration for: {', '.join(usable)} → {settings.calibration_path}")
            else:
                print("Nothing saved: no calibration beat the default formula.")

    out = Path(args.out) if args.out else ROOT / "experiments" / "output" / (
        f"benchmark-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Report written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
