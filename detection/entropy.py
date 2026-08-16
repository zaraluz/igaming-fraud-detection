"""
entropy.py

Phase 3: Shannon entropy signals for detecting mechanically regular
betting behavior (professionalized botting) -- low entropy means a
player's timing/stake barely varies, which is what a script produces
and a human rarely does by chance.
"""

import numpy as np
import pandas as pd


def _bin_edges(values: pd.Series, n_bins: int) -> np.ndarray:
    """
    Compute POPULATION-WIDE quantile bin edges for a continuous
    variable -- every player gets binned against the same reference
    scale. Per-player quantiles would flatten any player's own
    distribution into ~uniform bins by construction (a quantile cut
    always spreads a set evenly across itself), hiding the exact
    irregularity-or-regularity we're trying to measure.

    np.unique guards against duplicate edges when the data is heavily
    skewed (e.g. many identical stake values) -- pd.cut fails on
    non-increasing bin edges otherwise.
    """
    return np.unique(np.quantile(values, np.linspace(0, 1, n_bins + 1)))

def _shannon_entropy(bin_counts: np.ndarray) -> float:
    """
    Shannon entropy of a categorical frequency distribution,
    normalized to [0, 1] by dividing by the theoretical maximum
    (log(n_bins) -- the entropy of a perfectly uniform distribution).

    0 = all mass in a single bin (maximally regular/predictable --
    a bot). 1 = spread evenly across every bin (maximally irregular --
    natural human variation).
    """
    total = bin_counts.sum()
    if total == 0:
        return np.nan
    probabilities = bin_counts[bin_counts > 0] / total
    raw_entropy = -np.sum(probabilities * np.log(probabilities))
    max_entropy = np.log(len(bin_counts))
    return raw_entropy / max_entropy if max_entropy > 0 else np.nan

MIN_BETS_FOR_ENTROPY = 5  # too few bets means too few gaps to trust the entropy reading

def _entropy_by_player(
    values_by_player, bet_counts: pd.Series, edges: np.ndarray
) -> pd.Series:
    """
    Shared aggregation step for every entropy signal: bin each
    player's own values against the population-wide edges, then
    Shannon-entropy the resulting per-player distribution. Centralized
    here so every entropy signal applies MIN_BETS_FOR_ENTROPY the
    exact same way.
    """
    def _entropy_for_group(group: pd.Series) -> float:
        if bet_counts.get(group.name, 0) < MIN_BETS_FOR_ENTROPY:
            return np.nan
        bin_counts, _ = np.histogram(group, bins=edges)
        return _shannon_entropy(bin_counts)

    return values_by_player.apply(_entropy_for_group)

def compute_timing_entropy(bets_df: pd.DataFrame, n_bins: int = 6) -> pd.Series:
    """
    Timing entropy per player_id: how regular the gaps between a
    player's consecutive bets are. A mechanical bot fires at a
    near-fixed cadence -- low entropy. A human's natural pace varies --
    high entropy.

    Players with fewer than MIN_BETS_FOR_ENTROPY bets return NaN --
    too few gaps to tell "regular" apart from coincidence.

    Returns
    -------
    pd.Series indexed by player_id, entropy in [0, 1] (NaN below the
    minimum bet count).
    """
    sorted_bets = bets_df.sort_values(["player_id", "placed_at"])
    gaps = sorted_bets.groupby("player_id")["placed_at"].diff().dt.total_seconds()
    gap_by_player = sorted_bets.assign(gap_seconds=gaps).dropna(subset=["gap_seconds"])

    edges = _bin_edges(gap_by_player["gap_seconds"], n_bins)
    bet_counts = bets_df.groupby("player_id").size()

    entropy = _entropy_by_player(gap_by_player.groupby("player_id")["gap_seconds"], bet_counts, edges)
    return entropy.rename("timing_entropy")

def compute_stake_entropy(bets_df: pd.DataFrame, n_bins: int = 6) -> pd.Series:
    """
    Stake entropy per player_id: how varied a player's bet sizes are.
    A bot cycling through a small fixed set of stakes (Phase 1,
    BOTTING_STAKE_VALUES) produces low entropy. A human's natural
    stake sizing (log-normal, see generate_sportsbook_bets.py) spreads
    across many distinct values -- high entropy.

    Returns
    -------
    pd.Series indexed by player_id, entropy in [0, 1] (NaN below the
    minimum bet count).
    """
    edges = _bin_edges(bets_df["stake"], n_bins)
    bet_counts = bets_df.groupby("player_id").size()

    entropy = _entropy_by_player(bets_df.groupby("player_id")["stake"], bet_counts, edges)
    return entropy.rename("stake_entropy")

if __name__ == "__main__":
    import os

    DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    bets_df = pd.read_parquet(os.path.join(DATA_DIR, "sportsbook_bets.parquet"))
    players_df = pd.read_parquet(os.path.join(DATA_DIR, "players.parquet"))

    timing_entropy = compute_timing_entropy(bets_df)
    stake_entropy = compute_stake_entropy(bets_df)

    print("Timing entropy -- overall distribution:\n", timing_entropy.describe(), "\n")
    print("Stake entropy -- overall distribution:\n", stake_entropy.describe(), "\n")

    # Validation against ground truth (see Notion Log de decisões,
    # Fase 3 planejamento): professionalized_botting players should
    # show noticeably lower entropy in both dimensions than the
    # general population.
    botting_ids = players_df.loc[players_df["fraud_type"] == "professionalized_botting", "player_id"]
    print(
        "Timing entropy -- professionalized_botting avg:",
        timing_entropy.loc[timing_entropy.index.isin(botting_ids)].mean(),
        "| population avg:", timing_entropy.mean(), "\n"
    )
    print(
        "Stake entropy -- professionalized_botting avg:",
        stake_entropy.loc[stake_entropy.index.isin(botting_ids)].mean(),
        "| population avg:", stake_entropy.mean(), "\n"
    )