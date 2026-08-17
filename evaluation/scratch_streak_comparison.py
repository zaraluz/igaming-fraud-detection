"""
scratch_streak_comparison.py

Phase 7: standalone, throwaway comparison script -- NOT part of the
production evaluation pipeline (evaluate.py). Tests whether
compute_live_casino_max_win_streak() (detection/streaks.py) beats, or
combined with, the win-rate z-test already applied in
flag_live_casino_advantage() (detection/risk_rules.py, Task 1).

Does NOT decide anything on its own and does NOT write back to
risk_rules.py -- prints a comparison table and a recommendation based
on pre-registered criteria (declared below, BEFORE any numbers are
computed), for a human to act on.
"""

import os
import sys

import duckdb
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "..", "processing", "warehouse.duckdb")
DATA_DIR = os.path.join(BASE_DIR, "..", "data")

sys.path.insert(0, os.path.join(BASE_DIR, "..", "detection"))
from risk_rules import flag_live_casino_advantage  # noqa: E402  (Config A, as applied in Task 1)
from streaks import compute_live_casino_max_win_streak, MIN_LIVE_CASINO_ROUNDS_FOR_STREAK  # noqa: E402

PRE_REGISTERED_CRITERIA = """
Pre-registered decision criteria (declared before running any comparison):
  - If (B) alone beats (A) in FP while maintaining recall >= 4/6:
      recommend replacing (A) with (B).
  - If (C) beats both (A) and (B) isolated in recall without inflating
      FP much beyond the best of both (operationalized here as:
      FP(C) <= 1.5 * min(FP(A), FP(B_best))):
      recommend (C).
  - If neither beats (A) (FP=7, recall=4/6): keep (A), document (B)/(C)
      as an attempt that did not beat the baseline -- a real result,
      not a failure.
"""


def load_player_features() -> pd.DataFrame:
    con = duckdb.connect(DB_PATH, read_only=True)
    pf = con.sql("SELECT * FROM player_features").df()
    con.close()
    return pf


def recall_and_fp(flagged: pd.Series, fraud_mask: pd.Series, is_fraud: pd.Series) -> tuple[int, int, int]:
    caught = int((flagged & fraud_mask).sum())
    total_fraud = int(fraud_mask.sum())
    fp = int((flagged & ~is_fraud).sum())
    return caught, total_fraud, fp


if __name__ == "__main__":
    print(PRE_REGISTERED_CRITERIA)

    player_features = load_player_features()
    rounds_df = pd.read_parquet(os.path.join(DATA_DIR, "casino_rounds.parquet"))
    streaks = compute_live_casino_max_win_streak(rounds_df)

    player_features = player_features.merge(
        streaks.reset_index().rename(columns={"index": "player_id"}), on="player_id", how="left"
    )

    fraud_mask = player_features["fraud_type"] == "live_casino_advantage"
    is_fraud = player_features["is_fraud"]

    results = {}

    # --- Config A: win-rate z-test with Yates correction (Task 1, already applied) ---
    flag_a = flag_live_casino_advantage(player_features)
    caught_a, total_fraud, fp_a = recall_and_fp(flag_a, fraud_mask, is_fraud)
    results["A (z-test, Yates, z>=2.5)"] = (caught_a, total_fraud, fp_a)

    # --- Config B: max_win_streak alone, at several population percentiles ---
    streak_eligible = player_features["total_live_casino_rounds"] >= MIN_LIVE_CASINO_ROUNDS_FOR_STREAK
    streak_col = player_features["live_casino_max_win_streak"]

    b_results = {}
    for pct in [0.90, 0.95, 0.97, 0.99]:
        threshold = streak_col[streak_eligible].quantile(pct)
        flag_b = streak_eligible & (streak_col >= threshold)
        caught_b, _, fp_b = recall_and_fp(flag_b, fraud_mask, is_fraud)
        b_results[pct] = (caught_b, fp_b, flag_b, threshold)
        results[f"B (streak, pct={pct})"] = (caught_b, total_fraud, fp_b)

    # Best isolated B config: highest recall, tie-broken by lowest FP.
    best_pct = max(b_results, key=lambda pct: (b_results[pct][0], -b_results[pct][1]))
    caught_b_best, fp_b_best, flag_b_best, threshold_b_best = b_results[best_pct]

    # --- Config C: OR-combine A with the best isolated B config ---
    flag_c = flag_a | flag_b_best
    caught_c, _, fp_c = recall_and_fp(flag_c, fraud_mask, is_fraud)
    results[f"C (A OR B best[pct={best_pct}])"] = (caught_c, total_fraud, fp_c)

    print("Comparison table (recall = caught/total_fraud_of_this_type, FP = false positives among legitimate players):\n")
    print(f"{'Config':<32} {'Recall':<12} {'FP':<6}")
    for label, (caught, total, fp) in results.items():
        print(f"{label:<32} {caught}/{total:<10} {fp:<6}")

    print(f"\nBest isolated B config: pct={best_pct} (threshold={threshold_b_best}) -- recall {caught_b_best}/{total_fraud}, FP {fp_b_best}")

    print("\n--- Applying pre-registered decision criteria ---")
    b_beats_a = (fp_b_best < fp_a) and (caught_b_best >= 4)
    c_beats_both = (
        caught_c > max(caught_a, caught_b_best)
        and fp_c <= 1.5 * min(fp_a, fp_b_best)
    )

    if b_beats_a:
        print(f"(B) beats (A): FP {fp_b_best} < {fp_a} with recall {caught_b_best}/{total_fraud} >= 4/6.")
        print("RECOMMENDATION: replace (A) with (B).")
    elif c_beats_both:
        print(f"(C) beats both (A) and (B) isolated: recall {caught_c}/{total_fraud}, FP {fp_c} (<= 1.5x best of A/B).")
        print("RECOMMENDATION: use (C), the OR-combination.")
    else:
        print(f"Neither (B) nor (C) beat (A) (A: recall {caught_a}/{total_fraud}, FP {fp_a}).")
        print("RECOMMENDATION: keep (A). (B)/(C) documented as attempts that did not beat the baseline.")
