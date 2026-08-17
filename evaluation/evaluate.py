"""
evaluate.py

Phase 6: formal evaluation of Phase 3's detection output against
ground truth (is_fraud/fraud_type). Doesn't recompute detection logic
-- reads risk_scores (already persisted to warehouse.duckdb by
risk_rules.py) and player_features, joins them, and evaluates.
"""

import os
import json

import duckdb
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "..", "processing", "warehouse.duckdb")


def load_evaluation_data() -> pd.DataFrame:
    """
    Join risk_scores (Phase 3 output) with player_features ground
    truth (fraud_type, is_fraud). One row per player_id.
    """
    con = duckdb.connect(DB_PATH, read_only=True)
    df = con.sql("""
        SELECT
            risk_scores.*,
            player_features.fraud_type,
            player_features.is_fraud
        FROM risk_scores
        LEFT JOIN player_features
            ON risk_scores.player_id = player_features.player_id
    """).df()
    con.close()
    return df

def compute_confusion_matrix(labeled: pd.DataFrame) -> pd.DataFrame:
    """
    Rows: true fraud_type (legitimate players grouped as
    "legitimate"). Columns: predicted risk_category. Formalizes the
    per-fraud_type recall that already exists as loose prints in
    risk_rules.py's __main__, as an actual table.
    """
    labeled = labeled.copy()
    labeled["true_label"] = labeled["fraud_type"].fillna("legitimate")

    matrix = pd.crosstab(labeled["true_label"], labeled["risk_category"])
    return matrix

import matplotlib.pyplot as plt
import seaborn as sns


def plot_confusion_matrix(confusion: pd.DataFrame, output_path: str) -> None:
    """
    Heatmap of the confusion matrix, colored by ROW percentage (recall
    per class) rather than raw count -- raw magnitude would make the
    legitimate/Low Risk cell (1,419) so dominant that every fraud row
    would look flat by comparison. Annotations still show the real
    counts; only the color intensity is normalized.
    """
    row_pct = confusion.div(confusion.sum(axis=1), axis=0)

    plt.figure(figsize=(6, 5))
    sns.heatmap(
        row_pct,
        annot=confusion,
        fmt="d",
        cmap="Reds",
        cbar_kws={"label": "% of row (recall per class)"},
    )
    plt.title("Detection results vs. ground truth (fraud_type)")
    plt.ylabel("True label")
    plt.xlabel("Predicted risk_category")
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()
    print(f"Saved confusion matrix heatmap to {output_path}")

FLAG_COLUMNS = [
    "device_anomaly",
    "ip_anomaly",
    "cpf_mismatch",
    "botting_pattern",
    "hedge_betting_rings",
    "live_casino_advantage",
]
# hedge_betting_pattern removed 2026-08-16 -- dropped from risk_score
# in risk_rules.py (see Notion Log de decisões) after
# check_hedge_pattern_redundancy() confirmed zero unique recall.

def compute_error_analysis(labeled: pd.DataFrame) -> pd.DataFrame:
    """
    For every false positive (High Risk, not actually fraud), shows
    which specific flag(s) fired. Quantifies what's so far only been
    described qualitatively -- e.g. how many of the ~21 false
    positives trace to hedge_betting_rings (the statistical collision
    already documented in Phase 3) vs. other flags.
    """
    false_positives = labeled[
        (labeled["risk_category"] == "High Risk") & (~labeled["is_fraud"])
    ].copy()

    false_positives["triggered_flags"] = false_positives[FLAG_COLUMNS].apply(
        lambda row: ", ".join(col for col in FLAG_COLUMNS if row[col]), axis=1
    )
    false_positives["num_flags_triggered"] = false_positives[FLAG_COLUMNS].sum(axis=1)

    return false_positives[["player_id", "num_flags_triggered", "triggered_flags"] + FLAG_COLUMNS]

def check_hedge_pattern_redundancy(labeled: pd.DataFrame) -> None:
    """
    Does hedge_betting_pattern ever catch a true hedge_betting player
    that hedge_betting_rings misses? If not, the individual pattern
    flag is pure false-positive cost with zero unique recall.
    """
    hedge_fraud = labeled[labeled["fraud_type"] == "hedge_betting"]
    unique_to_pattern = hedge_fraud[
        hedge_fraud["hedge_betting_pattern"] & ~hedge_fraud["hedge_betting_rings"]
    ]
    print(f"hedge_betting players caught ONLY by the individual pattern flag: {len(unique_to_pattern)}")

def compute_summary_metrics(labeled: pd.DataFrame) -> dict:
    high_risk = labeled["risk_category"] == "High Risk"
    is_fraud = labeled["is_fraud"]

    recall = high_risk[is_fraud].mean()
    fp_rate = high_risk[~is_fraud].mean()
    precision = labeled.loc[high_risk, "is_fraud"].mean()
    f1 = 2 * (precision * recall) / (precision + recall)

    return {
        "total_players": len(labeled),
        "recall": round(float(recall), 3),
        "false_positive_rate": round(float(fp_rate), 4),
        "precision": round(float(precision), 3),
        "f1_score": round(float(f1), 3),
    }


def write_outputs(
    labeled: pd.DataFrame,
    confusion: pd.DataFrame,
    errors: pd.DataFrame,
    summary: dict,
) -> None:
    """
    Persists everything as versioned artifacts -- CSV for row-level
    detail (reproducible, diffable across runs), JSON for the
    aggregated numbers. This is what actually satisfies the JD's
    "Trusted Data... primary Source of Truth" -- a number printed to
    a terminal isn't a source of truth, a versioned file is.
    """
    labeled.to_csv(os.path.join(BASE_DIR, "evaluation_results.csv"), index=False)

    flag_counts = errors[FLAG_COLUMNS].sum().sort_values(ascending=False).to_dict()

    output = {
        "summary": summary,
        "confusion_matrix": confusion.to_dict(),
        "false_positive_count": len(errors),
        "false_positive_flag_breakdown": flag_counts,
    }
    with open(os.path.join(BASE_DIR, "evaluation_summary.json"), "w") as f:
        json.dump(output, f, indent=2)

    print("\nWrote evaluation_results.csv and evaluation_summary.json")
    print("\nMarkdown summary (paste into README/Notion):\n")
    print("| Metric | Value |")
    print("|---|---|")
    for key, value in summary.items():
        print(f"| {key} | {value} |")

if __name__ == "__main__":
    labeled = load_evaluation_data()
    print(f"Loaded {len(labeled)} players.")
    print(labeled["risk_category"].value_counts())

    confusion = compute_confusion_matrix(labeled)
    print("\nConfusion matrix (rows=true fraud_type, cols=predicted risk_category):")
    print(confusion)

    output_path = os.path.join(BASE_DIR, "confusion_matrix.png")
    plot_confusion_matrix(confusion, output_path)

    errors = compute_error_analysis(labeled)
    print(f"\nFalse positives: {len(errors)}")
    print("\nWhich flag triggered each false positive (count):")
    print(errors[FLAG_COLUMNS].sum().sort_values(ascending=False))

    # check_hedge_pattern_redundancy(labeled) -- investigation complete
    # (2026-08-16): confirmed 0 unique recall, hedge_betting_pattern
    # was removed from compute_risk_score() in risk_rules.py as a
    # result. Function stays defined above as the documented method,
    # not called here since labeled no longer carries that column.

    summary = compute_summary_metrics(labeled)
    write_outputs(labeled, confusion, errors, summary)