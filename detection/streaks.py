"""
streaks.py

Phase 7: detects concentrated win streaks in Live Casino play --
structural signal (rare improbable run of consecutive wins), not an
aggregate ratio. A player exploiting transmission delay or dealer
collusion wins in CONCENTRATED bursts when the advantage is active,
not spread evenly across their whole history -- an aggregate ratio
dilutes this exactly like professionalized_botting's fixed-count
overwrite diluted entropy before the fraction-based fix (Phase 3).

STATUS: exploratory, NOT integrated into risk_rules.py. Tested against
ground truth in evaluation/scratch_streak_comparison.py -- at
realistic Live Casino win rates (~0.25-0.50) and round volumes
(~100/player), win streaks of 3-4 aren't rare enough in the organic
population to separate signal from noise; every percentile tested
underperformed the win-rate z-test already in production
(flag_live_casino_advantage(), risk_rules.py). Kept in the repo as a
documented dead end, not a bug -- see Notion Log de decisões,
"live_casino_advantage: a jornada completa".
"""

import pandas as pd


MIN_LIVE_CASINO_ROUNDS_FOR_STREAK = 5


def compute_live_casino_max_win_streak(rounds_df: pd.DataFrame) -> pd.Series:
    """
    Longest run of consecutive Live Casino wins (payout > 0) per
    player_id, ordered by played_at. Self-normalizing by design: a
    player with few rounds cannot produce a long streak regardless of
    threshold, unlike a ratio metric that needs an explicit sample-size
    guard.

    Returns
    -------
    pd.Series indexed by player_id. Players below
    MIN_LIVE_CASINO_ROUNDS_FOR_STREAK return NaN.
    """
    live_casino = rounds_df[rounds_df["game_type"] == "Live Casino"].sort_values(
        ["player_id", "played_at"]
    )
    round_counts = live_casino.groupby("player_id").size()

    def _max_streak(wins: pd.Series) -> int:
        group_ids = (wins != wins.shift()).cumsum()
        run_lengths = wins.groupby(group_ids).transform("size")
        return int(run_lengths[wins].max()) if wins.any() else 0

    streaks = live_casino.groupby("player_id")["payout"].apply(lambda s: _max_streak(s > 0))
    streaks = streaks.where(round_counts >= MIN_LIVE_CASINO_ROUNDS_FOR_STREAK)
    return streaks.rename("live_casino_max_win_streak")


if __name__ == "__main__":
    import os

    DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    rounds_df = pd.read_parquet(os.path.join(DATA_DIR, "casino_rounds.parquet"))
    streaks = compute_live_casino_max_win_streak(rounds_df)
    print("Max win streak -- overall distribution:\n", streaks.describe(), "\n")

    players_df = pd.read_parquet(os.path.join(DATA_DIR, "players.parquet"))
    fraud_ids = players_df.loc[players_df["fraud_type"] == "live_casino_advantage", "player_id"]
    print(
        "Max win streak -- live_casino_advantage avg:",
        streaks.loc[streaks.index.isin(fraud_ids)].mean(),
        "| population avg:", streaks.mean()
    )
