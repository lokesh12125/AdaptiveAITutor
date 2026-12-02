"""
experiments/sample_cases.py
---------------------------
Run the sample answers in data/sample_cases.json (strong, partial, incorrect,
irrelevant, generic, keyword stuffing, copied, gibberish, empty, too short)
through the real evaluation pipeline with your configured LLM provider, and
check each verdict and score against the expected range.

    python -m experiments.sample_cases            # needs an API key in .env

Nothing is written to the evaluations database.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    logging.basicConfig(level=logging.ERROR)
    from app.evaluator import evaluate_answer
    from config import get_settings
    from database.session import init_db

    settings = get_settings()
    if not any(settings.api_key_for(p) for p in settings.provider_order):
        print("No LLM API key configured. Set GEMINI_API_KEY (or OPENAI_API_KEY / ANTHROPIC_API_KEY) in .env.")
        return 2
    init_db()
    data = json.loads((ROOT / "data" / "sample_cases.json").read_text(encoding="utf-8"))
    print(f"Question: {data['question']}\n")
    print(f"{'case':<18}{'verdict':<20}{'score':>7}  {'expected':<34}result")
    failures = 0
    for case in data["cases"]:
        result = evaluate_answer(
            data["question"], data["reference_answer"], case["answer"], key_points=data["key_points"],
            topic=data["topic"], difficulty=data["difficulty"], max_marks=data["max_marks"], persist=False,
        )
        if "expected_rejection" in case:
            ok = result.get("error_type") == "validation"
            print(f"{case['name']:<18}{'rejected' if ok else '-':<20}{'':>7}  {'rejected':<34}{'PASS' if ok else 'FAIL'}")
            failures += not ok
            continue
        if "error" in result:
            print(f"{case['name']:<18}ERROR: {result['error']}")
            failures += 1
            continue
        b = result["scores"]["breakdown"]
        lo, hi = case["expected_percent"]
        ok = b["verdict"] in case["expected_verdicts"] and lo <= b["percentage"] <= hi
        expected = f"{'/'.join(case['expected_verdicts'])} {lo}-{hi}%"
        print(f"{case['name']:<18}{b['verdict']:<20}{b['percentage']:>6.1f}%  {expected:<34}{'PASS' if ok else 'FAIL'}")
        failures += not ok
    print(f"\n{len(data['cases']) - failures}/{len(data['cases'])} cases as expected.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
