"""
experiments/plots.py
--------------------
Visualization functions for ExplainGrade-AI experimental results.
Generates: score distributions, similarity vs LLM scatter, comparison charts.
"""

import os
import numpy as np
import matplotlib
matplotlib.use("Agg")   # Non-interactive backend (works in Streamlit too)
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import seaborn as sns
from pathlib import Path

# ─────────────────────────────────────────────
# Plot Styling
# ─────────────────────────────────────────────

PALETTE = {
    "primary":    "#4C72B0",
    "secondary":  "#DD8452",
    "success":    "#55A868",
    "danger":     "#C44E52",
    "neutral":    "#8172B2",
    "background": "#F8F9FA",
}

plt.rcParams.update({
    "figure.facecolor": PALETTE["background"],
    "axes.facecolor":   PALETTE["background"],
    "axes.spines.top":  False,
    "axes.spines.right":False,
    "font.family":      "DejaVu Sans",
    "font.size":        11,
})

OUTPUT_DIR = Path("experiments/output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# Helper: Extract scores from results list
# ─────────────────────────────────────────────

def _extract(results: list, key: str) -> list:
    return [r["scores"][key] for r in results if "scores" in r]


# ─────────────────────────────────────────────
# 1. Score Distribution Histogram
# ─────────────────────────────────────────────

def plot_score_distribution(results: list, save: bool = True) -> plt.Figure:
    """
    Histogram comparing final, similarity, and LLM score distributions.
    """
    final_scores = _extract(results, "final_score")
    sim_scores   = _extract(results, "similarity_score")
    llm_scores   = _extract(results, "llm_score")

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    fig.suptitle("Score Distributions", fontsize=14, fontweight="bold", y=1.02)

    data_info = [
        (final_scores, "Final Score",      PALETTE["primary"]),
        (sim_scores,   "Similarity Score", PALETTE["secondary"]),
        (llm_scores,   "LLM Score",        PALETTE["success"]),
    ]

    for ax, (data, label, color) in zip(axes, data_info):
        ax.hist(data, bins=10, range=(0, 10), color=color, alpha=0.85, edgecolor="white")
        ax.set_title(label, fontweight="bold")
        ax.set_xlabel("Score (0–10)")
        ax.set_ylabel("Count")
        ax.axvline(np.mean(data), color="red", linestyle="--", alpha=0.8, label=f"Mean: {np.mean(data):.1f}")
        ax.legend(fontsize=9)

    plt.tight_layout()
    if save:
        path = OUTPUT_DIR / "score_distribution.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        print(f"[Plot] Saved: {path}")
    return fig


# ─────────────────────────────────────────────
# 2. Similarity vs LLM Score Scatter
# ─────────────────────────────────────────────

def plot_similarity_vs_llm(results: list, save: bool = True) -> plt.Figure:
    """
    Scatter plot: Similarity Score vs LLM Score, colored by Final Score.
    """
    sim   = _extract(results, "similarity_score")
    llm   = _extract(results, "llm_score")
    final = _extract(results, "final_score")

    fig, ax = plt.subplots(figsize=(8, 6))
    scatter = ax.scatter(sim, llm, c=final, cmap="RdYlGn",
                         s=100, alpha=0.85, edgecolors="white", linewidths=0.5,
                         vmin=0, vmax=10)

    cbar = plt.colorbar(scatter, ax=ax)
    cbar.set_label("Final Score", rotation=270, labelpad=15)

    # Diagonal reference line
    ax.plot([0, 10], [0, 10], "k--", alpha=0.3, label="y = x")

    ax.set_xlabel("Similarity Score", fontsize=12)
    ax.set_ylabel("LLM Score", fontsize=12)
    ax.set_title("Similarity Score vs LLM Score\n(colored by Final Score)", fontsize=13, fontweight="bold")
    ax.set_xlim(0, 10.5)
    ax.set_ylim(0, 10.5)
    ax.legend(fontsize=9)

    plt.tight_layout()
    if save:
        path = OUTPUT_DIR / "similarity_vs_llm.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        print(f"[Plot] Saved: {path}")
    return fig


# ─────────────────────────────────────────────
# 3. Predicted vs Ground Truth
# ─────────────────────────────────────────────

def plot_predicted_vs_truth(results: list, save: bool = True) -> plt.Figure:
    """
    Scatter plot of system scores vs ground truth (where available).
    """
    records = [(r["ground_truth_score"], r["scores"]["final_score"])
               for r in results if r.get("ground_truth_score") is not None and "scores" in r]

    if not records:
        print("[Plot] No ground truth available for this plot.")
        return None

    truth, pred = zip(*records)

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.scatter(truth, pred, color=PALETTE["primary"], s=80, alpha=0.8, edgecolors="white")

    lim = [0, 11]
    ax.plot(lim, lim, "r--", alpha=0.6, label="Perfect Prediction")

    ax.set_xlabel("Ground Truth Score", fontsize=12)
    ax.set_ylabel("Predicted Final Score", fontsize=12)
    ax.set_title("Predicted Score vs Ground Truth", fontsize=13, fontweight="bold")
    ax.set_xlim(0, 10.5)
    ax.set_ylim(0, 10.5)
    ax.legend(fontsize=9)

    plt.tight_layout()
    if save:
        path = OUTPUT_DIR / "predicted_vs_truth.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        print(f"[Plot] Saved: {path}")
    return fig


# ─────────────────────────────────────────────
# 4. Keyword Baseline Comparison Bar Chart
# ─────────────────────────────────────────────

def plot_baseline_comparison(results: list, save: bool = True) -> plt.Figure:
    """
    Bar chart comparing keyword baseline vs hybrid system scores per record.
    """
    from utils.preprocessing import preprocess

    labels, baseline_scores, hybrid_scores = [], [], []

    for i, r in enumerate(results[:10]):   # limit to 10 for readability
        if "scores" not in r:
            continue

        # Simple keyword baseline: overlap ratio
        m_tokens = set(preprocess(r.get("model_answer", "")).split())
        s_tokens = set(preprocess(r.get("student_answer", "")).split())
        overlap  = len(m_tokens & s_tokens) / len(m_tokens) if m_tokens else 0
        baseline = round(overlap * 10, 2)

        labels.append(f"Q{r.get('id', i+1)}")
        baseline_scores.append(baseline)
        hybrid_scores.append(r["scores"]["final_score"])

    x = np.arange(len(labels))
    width = 0.35

    fig, ax = plt.subplots(figsize=(12, 5))
    bars1 = ax.bar(x - width/2, baseline_scores, width, label="Keyword Baseline",
                   color=PALETTE["danger"], alpha=0.8)
    bars2 = ax.bar(x + width/2, hybrid_scores, width, label="Hybrid System",
                   color=PALETTE["primary"], alpha=0.8)

    ax.set_xlabel("Question ID", fontsize=12)
    ax.set_ylabel("Score (0–10)", fontsize=12)
    ax.set_title("Keyword Baseline vs Hybrid LLM System", fontsize=13, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 11)
    ax.legend()
    ax.bar_label(bars1, padding=2, fontsize=8, fmt="%.1f")
    ax.bar_label(bars2, padding=2, fontsize=8, fmt="%.1f")

    plt.tight_layout()
    if save:
        path = OUTPUT_DIR / "baseline_comparison.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        print(f"[Plot] Saved: {path}")
    return fig


# ─────────────────────────────────────────────
# 5. Single Answer Radial / Bar Breakdown
# ─────────────────────────────────────────────

def plot_single_score_breakdown(scores: dict, save: bool = False) -> plt.Figure:
    """
    Horizontal bar chart for a single evaluation's score breakdown.
    Suitable for embedding in Streamlit.
    """
    labels  = ["Similarity Score", "LLM Score", "Final Score"]
    values  = [scores.get("similarity_score", 0),
               scores.get("llm_score", 0),
               scores.get("final_score", 0)]
    colors  = [PALETTE["secondary"], PALETTE["success"], PALETTE["primary"]]

    fig, ax = plt.subplots(figsize=(7, 3))
    bars = ax.barh(labels, values, color=colors, alpha=0.85, edgecolor="white")
    ax.set_xlim(0, 10)
    ax.set_xlabel("Score (0–10)", fontsize=11)
    ax.set_title("Score Breakdown", fontsize=12, fontweight="bold")
    ax.bar_label(bars, fmt="%.2f", padding=4, fontsize=10)

    plt.tight_layout()
    if save:
        path = OUTPUT_DIR / "single_breakdown.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
    return fig


if __name__ == "__main__":
    # Synthetic data test
    import random
    random.seed(42)

    mock_results = []
    for i in range(12):
        s = random.uniform(3, 10)
        l = random.uniform(3, 10)
        f = 0.4 * s + 0.6 * l
        mock_results.append({
            "id": i + 1,
            "model_answer": "Reference answer text here.",
            "student_answer": "Student answer text here.",
            "ground_truth_score": random.uniform(3, 10),
            "scores": {
                "similarity_score": round(s, 2),
                "llm_score": round(l, 2),
                "final_score": round(f, 2),
            },
        })

    plot_score_distribution(mock_results)
    plot_similarity_vs_llm(mock_results)
    plot_predicted_vs_truth(mock_results)
    plot_baseline_comparison(mock_results)
    print("All plots saved to experiments/output/")
