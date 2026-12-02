"""
experiments/evaluation_metrics.py
----------------------------------
Compute evaluation metrics comparing system scores to ground truth (0-10).
Includes MAE, RMSE, Pearson and Spearman correlation, quadratic weighted
kappa (QWK, the standard agreement metric in automated answer scoring), and
the share of predictions within one point of the truth.
"""

import numpy as np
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
    """Compute Pearson correlation coefficient (0.0 when undefined)."""
    if len(y_true) < 2 or len(set(y_true)) < 2 or len(set(y_pred)) < 2:
        return 0.0
    r, _ = scipy_stats.pearsonr(y_true, y_pred)
    return float(r)


def spearman_correlation(y_true: list, y_pred: list) -> float:
    """Spearman rank correlation (0.0 when undefined)."""
    if len(y_true) < 2 or len(set(y_true)) < 2 or len(set(y_pred)) < 2:
        return 0.0
    rho, _ = scipy_stats.spearmanr(y_true, y_pred)
    return float(rho)


def quadratic_weighted_kappa(y_true: list, y_pred: list) -> float:
    """
    QWK on the 0-10 scale, with both series rounded to whole points.

    1.0 is perfect agreement, 0.0 is chance level. Datasets graded 0-5 in
    half points map exactly onto these 11 bins after scaling to 0-10.
    """
    from sklearn.metrics import cohen_kappa_score

    true_bins = np.clip(np.rint(np.asarray(y_true, dtype=float)), 0, 10).astype(int)
    pred_bins = np.clip(np.rint(np.asarray(y_pred, dtype=float)), 0, 10).astype(int)
    if len(true_bins) < 2 or (len(set(true_bins)) < 2 and len(set(pred_bins)) < 2):
        return 0.0
    return float(cohen_kappa_score(true_bins, pred_bins, weights="quadratic", labels=list(range(11))))


def within_tolerance(y_true: list, y_pred: list, tolerance: float = 1.0) -> float:
    """Share of predictions within `tolerance` points of the truth."""
    diff = np.abs(np.asarray(y_true, dtype=float) - np.asarray(y_pred, dtype=float))
    return float(np.mean(diff <= tolerance + 1e-9)) if len(diff) else 0.0


def _component_metrics(y_true: list, y_pred: list) -> dict:
    return {
        "MAE": round(mean_absolute_error(y_true, y_pred), 4),
        "RMSE": round(root_mean_squared_error(y_true, y_pred), 4),
        "Pearson": round(pearson_correlation(y_true, y_pred), 4),
        "Spearman": round(spearman_correlation(y_true, y_pred), 4),
        "QWK": round(quadratic_weighted_kappa(y_true, y_pred), 4),
        "Within1": round(within_tolerance(y_true, y_pred), 4),
        "mean": round(float(np.mean(y_pred)), 4),
        "std": round(float(np.std(y_pred)), 4),
    }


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
        if r.get("ground_truth_score") is not None and r.get("scores")
    ]

    if not records_with_gt:
        return {"error": "No ground truth scores available."}

    y_true        = [r["ground_truth_score"] for r in records_with_gt]
    y_final       = [r["scores"]["final_score"] for r in records_with_gt]
    y_similarity  = [r["scores"]["similarity_score"] for r in records_with_gt]
    y_llm         = [r["scores"]["llm_score"] for r in records_with_gt]

    return {
        "n_samples": len(records_with_gt),
        "final_score": _component_metrics(y_true, y_final),
        "similarity_score": _component_metrics(y_true, y_similarity),
        "llm_score": _component_metrics(y_true, y_llm),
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

    width = 78
    print("\n" + "=" * width)
    print(f"  EVALUATION METRICS  (n={metrics['n_samples']}, scores on a 0-10 scale)")
    print("=" * width)
    fmt = "  {:<18} {:>8} {:>8} {:>8} {:>9} {:>8} {:>9}"
    print(fmt.format("Component", "MAE", "RMSE", "Pearson", "Spearman", "QWK", "Within±1"))
    print("-" * width)
    for key in ["final_score", "llm_score", "similarity_score"]:
        m = metrics[key]
        label = key.replace("_", " ").title()
        print(fmt.format(label, m["MAE"], m["RMSE"], m["Pearson"], m["Spearman"], m["QWK"], m["Within1"]))
    print("=" * width)
    gt = metrics["ground_truth_stats"]
    print(f"  Ground Truth  mean={gt['mean']}  std={gt['std']}  [{gt['min']}–{gt['max']}]")
    print("=" * width + "\n")


if __name__ == "__main__":
    # Quick test with synthetic data
    mock_results = [
        {"ground_truth_score": 7.5, "scores": {"final_score": 7.2, "similarity_score": 6.8, "llm_score": 7.5}},
        {"ground_truth_score": 9.0, "scores": {"final_score": 8.8, "similarity_score": 8.5, "llm_score": 9.0}},
        {"ground_truth_score": 5.5, "scores": {"final_score": 5.8, "similarity_score": 5.2, "llm_score": 6.2}},
    ]
    metrics = compute_all_metrics(mock_results)
    print_metrics_table(metrics)
