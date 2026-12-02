import json

import pytest

from experiments import benchmark
from experiments.evaluation_metrics import compute_all_metrics, quadratic_weighted_kappa, within_tolerance


def test_loads_bundled_dataset():
    records = benchmark.load_records("data/dataset.json")
    assert len(records) == 15
    assert records[0]["score"] == records[0]["human_score"]  # already on 0-10


def test_csv_aliases_and_score_scaling(tmp_path):
    path = tmp_path / "mohler.csv"
    path.write_text(
        "id,question,desired_answer,student_answer,score_avg\n"
        "1,What is a stack?,A LIFO data structure.,Last in first out list.,4.5\n"
        "2,What is a queue?,A FIFO data structure.,,3\n",  # empty answer is skipped
        encoding="utf-8",
    )
    records = benchmark.load_records(path, max_score=5)
    assert len(records) == 1
    assert records[0]["model_answer"] == "A LIFO data structure."
    assert records[0]["score"] == 9.0


def test_out_of_range_score_suggests_max_score(tmp_path):
    path = tmp_path / "d.json"
    path.write_text(json.dumps([{"question": "Q?", "reference": "R", "answer": "A", "score": 4}]))
    with pytest.raises(benchmark.DatasetError, match="max-score"):
        benchmark.load_records(path, max_score=3)


def test_qwk_and_tolerance():
    assert quadratic_weighted_kappa([2, 5, 8, 10], [2, 5, 8, 10]) == 1.0
    assert quadratic_weighted_kappa([2, 5, 8, 10], [10, 8, 5, 2]) < 0
    assert within_tolerance([5, 5, 5], [5.5, 6, 7.5]) == pytest.approx(2 / 3)


def test_metrics_include_new_fields():
    results = [
        {"ground_truth_score": t, "scores": {"final_score": p, "similarity_score": p, "llm_score": p}}
        for t, p in [(2, 3), (5, 5), (8, 7), (9, 9.5)]
    ]
    metrics = compute_all_metrics(results)["final_score"]
    assert {"MAE", "RMSE", "Pearson", "Spearman", "QWK", "Within1"} <= set(metrics)


def test_cli_runs_end_to_end_without_writing_evaluations(tmp_path, capsys):
    from database.repository import Repository

    out = tmp_path / "report.json"
    assert benchmark.main(["data/dataset.json", "--limit", "4", "--out", str(out), "--fit-calibration"]) == 0

    report = json.loads(out.read_text())
    assert report["config"]["records"] == 4
    assert report["metrics"]["n_samples"] == 4
    assert len(report["rows"]) == 4 and report["rows"][0]["truth"] is not None
    assert "rule-based" in report["calibration"]
    assert Repository.get_dashboard_stats()["total_evaluations"] == 0
    assert "QWK" in capsys.readouterr().out
