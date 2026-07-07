"""
experiments/evaluation_metrics.py
----------------------------------
Compute evaluation metrics comparing system scores to ground truth.
Includes MAE, RMSE, Pearson correlation, and per-record comparison.
"""

import json
import numpy as np
from pathlib import Path
from scipy import stats as scipy_stats


def mean_absolute_error(y_true: list, y_pred: list) -> float:
    """Compute Mean Absolute Error between true and predicted scores."""
    y_true = np.array(y_true, dtype=float)
    y_pred = np.array(y_pred, dtype=float)
    return float(np.mean(np.abs(y_true - y_pred)))


def root_mean_squared_error(y_true: list, y_pred: list) -> float:
    """Compute Root Mean Squared Error."""
    y_true = np.array(y_true, dtype=float)
    y_pred = np.array(y_pred, dtype=float)
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def pearson_correlation(y_true: list, y_pred: list) -> float:
    """Compute Pearson correlation coefficient."""
    if len(y_true) < 2:
        return 0.0
    r, _ = scipy_stats.pearsonr(y_true, y_pred)
    return float(r)


def compute_all_metrics(results: list) -> dict:
    """
    Compute all evaluation metrics from a list of result dicts
    (each must have 'ground_truth_score' and 'scores.final_score').

    Args:
        results: Output from evaluator.evaluate_batch()

    Returns:
        Dict with MAE, RMSE, Pearson, and per-metric component stats.
    """
    records_with_gt = [
        r for r in results
        if r.get("ground_truth_score") is not None and "scores" in r
    ]

    if not records_with_gt:
        return {"error": "No ground truth scores available."}

    y_true        = [r["ground_truth_score"] for r in records_with_gt]
    y_final       = [r["scores"]["final_score"] for r in records_with_gt]
    y_similarity  = [r["scores"]["similarity_score"] for r in records_with_gt]
    y_llm         = [r["scores"]["llm_score"] for r in records_with_gt]

    return {
        "n_samples": len(records_with_gt),
        "final_score": {
            "MAE":      round(mean_absolute_error(y_true, y_final), 4),
            "RMSE":     round(root_mean_squared_error(y_true, y_final), 4),
            "Pearson":  round(pearson_correlation(y_true, y_final), 4),
            "mean":     round(float(np.mean(y_final)), 4),
            "std":      round(float(np.std(y_final)), 4),
        },
        "similarity_score": {
            "MAE":      round(mean_absolute_error(y_true, y_similarity), 4),
            "RMSE":     round(root_mean_squared_error(y_true, y_similarity), 4),
            "Pearson":  round(pearson_correlation(y_true, y_similarity), 4),
            "mean":     round(float(np.mean(y_similarity)), 4),
        },
        "llm_score": {
            "MAE":      round(mean_absolute_error(y_true, y_llm), 4),
            "RMSE":     round(root_mean_squared_error(y_true, y_llm), 4),
            "Pearson":  round(pearson_correlation(y_true, y_llm), 4),
            "mean":     round(float(np.mean(y_llm)), 4),
        },
        "ground_truth_stats": {
            "mean":     round(float(np.mean(y_true)), 4),
            "std":      round(float(np.std(y_true)), 4),
            "min":      round(float(np.min(y_true)), 4),
            "max":      round(float(np.max(y_true)), 4),
        },
    }


def print_metrics_table(metrics: dict) -> None:
    """Pretty-print metrics dict to console."""
    if "error" in metrics:
        print(f"[Metrics] Error: {metrics['error']}")
        return

    print("\n" + "=" * 55)
    print(f"  EVALUATION METRICS  (n={metrics['n_samples']})")
    print("=" * 55)
    fmt = "  {:<22} {:>8} {:>8} {:>8}"
    print(fmt.format("Metric", "MAE", "RMSE", "Pearson"))
    print("-" * 55)
    for key in ["final_score", "similarity_score", "llm_score"]:
        m = metrics[key]
        label = key.replace("_", " ").title()
        print(fmt.format(label, m["MAE"], m["RMSE"], m["Pearson"]))
    print("=" * 55)
    gt = metrics["ground_truth_stats"]
    print(f"  Ground Truth  mean={gt['mean']}  std={gt['std']}  [{gt['min']}–{gt['max']}]")
    print("=" * 55 + "\n")


if __name__ == "__main__":
    # Quick test with synthetic data
    mock_results = [
        {"ground_truth_score": 7.5, "scores": {"final_score": 7.2, "similarity_score": 6.8, "llm_score": 7.5}},
        {"ground_truth_score": 9.0, "scores": {"final_score": 8.8, "similarity_score": 8.5, "llm_score": 9.0}},
        {"ground_truth_score": 5.5, "scores": {"final_score": 5.8, "similarity_score": 5.2, "llm_score": 6.2}},
    ]
    metrics = compute_all_metrics(mock_results)
    print_metrics_table(metrics)
