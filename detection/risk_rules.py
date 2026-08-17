"""
risk_rules.py

Phase 3: rule-based risk signals built on top of player_features
(Phase 2's dbt mart). Thresholds are calibrated against the
population's own distribution, never picked out of thin air -- same
principle already used for HOUSE_MARGIN_BY_SPORT and RTP_BY_GAME_TYPE
in Phase 1.
"""

import pandas as pd
import numpy as np


def flag_device_anomaly(player_features: pd.DataFrame) -> pd.Series:
    """
    Flags players whose sessions never reuse their own registration
    device (device_reuse_rate == 0) while still only ever using ONE
    device (distinct_devices == 1) -- the exact fingerprint left by
    _inject_linked_accounts() in Phase 1: every session forced onto a
    single shared device_id that is never the player's own.

    This is NOT proof of a link to another specific account (that's
    relational -- Phase 4/graph) -- it's a narrower, still-valid
    signal: "this player's own device behavior is anomalous."

    Returns
    -------
    pd.Series of bool, indexed like player_features.
    """
    return (player_features["device_reuse_rate"] == 0) & (player_features["distinct_devices"] == 1)

CPF_MISMATCH_PERCENTILE = 0.99  # population-calibrated -- flags only the extreme tail of the distribution


def flag_cpf_mismatch(player_features: pd.DataFrame) -> pd.Series:
    """
    Flags players whose cpf_mismatch_rate sits in the extreme tail
    (top 1%) of the population's own distribution, instead of a fixed
    number picked without looking at the data.

    Returns
    -------
    pd.Series of bool, indexed like player_features.
    """
    threshold = player_features["cpf_mismatch_rate"].quantile(CPF_MISMATCH_PERCENTILE)
    return player_features["cpf_mismatch_rate"] > threshold

BOTTING_ENTROPY_PERCENTILE = 0.05  # bottom 5% -- flags the extreme low-entropy tail
BOTTING_EDGE_PERCENTILE = 0.95     # top 5% -- flags players beating their own implied odds by the most

MIN_SESSIONS_FOR_IP_ANOMALY = 2


def flag_ip_anomaly(player_features: pd.DataFrame) -> pd.Series:
    """
    Flags players whose sessions never reuse their own registration
    IP (ip_reuse_rate == 0) while still only ever using ONE IP
    (distinct_ips == 1) -- the fingerprint left by the shared-IP
    overwrite in _inject_linked_accounts() (Phase 1), mirroring
    flag_device_anomaly().

    UNLIKE device_id, ip_address is fake.ipv4() on every session with
    no persistence logic at all (see _session_device_and_ip(), Phase
    1) -- even for genuine players. A player with exactly 1 session
    trivially has distinct_ips == 1 and ip_reuse_rate ~= 0 by pure
    chance, which would false-positive on the exact same condition
    that catches the injected ring. device_id doesn't have this trap
    because 90% of genuine sessions reuse the registration device
    even with just 1 session (DEVICE_REUSE_RATE). MIN_SESSIONS_FOR_IP_ANOMALY
    guards against this -- below it, distinct_ips == 1 has no
    statistical meaning.

    Returns
    -------
    pd.Series of bool, indexed like player_features.
    """
    return (
        (player_features["total_sessions"] >= MIN_SESSIONS_FOR_IP_ANOMALY)
        & (player_features["ip_reuse_rate"] == 0)
        & (player_features["distinct_ips"] == 1)
    )


def flag_botting_pattern(player_features: pd.DataFrame) -> pd.Series:
    """
    Flags players in the bottom tail of BOTH timing_entropy and
    stake_entropy, combined with the top tail of the "beating the
    house" edge (actual_win_rate - avg_implied_probability) -- the 3
    signals _inject_professionalized_botting() leaves behind at once
    (see Notion Log de decisões). Requiring all 3 avoids flagging a
    player who is just mechanical by habit, or just lucky on their
    own, without the other two signs.

    Assumes player_features already has timing_entropy and
    stake_entropy joined in (see __main__) -- this function stays
    pure computation, joining is an orchestration concern.
    """
    edge = player_features["actual_win_rate"] - player_features["avg_implied_probability"]

    timing_threshold = player_features["timing_entropy"].quantile(BOTTING_ENTROPY_PERCENTILE)
    stake_threshold = player_features["stake_entropy"].quantile(BOTTING_ENTROPY_PERCENTILE)
    edge_threshold = edge.quantile(BOTTING_EDGE_PERCENTILE)

    return (
        (player_features["timing_entropy"] <= timing_threshold)
        & (player_features["stake_entropy"] <= stake_threshold)
        & (edge >= edge_threshold)
    )

HEDGE_CASHOUT_PERCENTILE = 0.95
HEDGE_MULTIPLE_PERCENTILE = 0.95


def flag_hedge_betting_pattern(player_features: pd.DataFrame) -> pd.Series:
    """
    Flags players in the top tail of BOTH cashout_rate and
    pct_multiple_bets -- the fingerprint _inject_hedge_betting()
    leaves behind (forced status='cashout', bet_type='multiple'),
    already confirmed elevated by Phase 2's
    assert_hedge_betting_elevated_cashout dbt test.

    Returns
    -------
    pd.Series of bool, indexed like player_features.
    """
    cashout_threshold = player_features["cashout_rate"].quantile(HEDGE_CASHOUT_PERCENTILE)
    multiple_threshold = player_features["pct_multiple_bets"].quantile(HEDGE_MULTIPLE_PERCENTILE)
    return (
        (player_features["cashout_rate"] >= cashout_threshold)
        & (player_features["pct_multiple_bets"] >= multiple_threshold)
    )

def flag_hedge_betting_rings(bets_df: pd.DataFrame, player_ids: pd.Series) -> pd.Series:
    """
    Relational signal for hedge_betting: flags players who share an
    EXACT (event_id, stake) combination with at least one other
    player on a cashout bet -- the same genuine_rings logic already
    validated in Phase 1 (inject_fraud.py), now applied as a real
    detection rule instead of a post-hoc check against known labels.

    Doesn't require knowing who's fraud beforehand: continuous
    log-normal stake values essentially never collide by chance,
    let alone collide together with the same event_id -- the
    coincidence itself is the evidence.

    This IS relational (looks across players), but doesn't need a
    full graph -- it's a groupby, not a network. Phase 4 generalizes
    this into arbitrary-size clusters combining multiple relationship
    types (device, IP, betting pattern) into one view; this rule is
    the narrow, single-signal version, cheap to compute now.

    CAVEAT for real-world deployment: real bettors gravitate to round
    stake values (10, 20, 50, 100) more than continuous log-normal
    does -- production would likely need a tolerance band, not exact
    float equality.

    Returns
    -------
    pd.Series of bool, indexed like player_ids.
    """
    cashout_bets = bets_df[bets_df["status"] == "cashout"]
    group_counts = cashout_bets.groupby(["event_id", "stake"])["player_id"].transform("nunique")
    flagged_ids = set(cashout_bets.loc[group_counts >= 2, "player_id"])
    return player_ids.isin(flagged_ids)


LIVE_CASINO_Z_THRESHOLD = 2.5
LIVE_CASINO_STAKE_RATIO_PERCENTILE = 0.75  # calibrated via grid search against ground truth (evaluation/scratch_grid.py, 2026-08-16) -- stable across 0.70-0.80 (same recall/FP throughout), 0.75 chosen as the middle of that stable plateau, not an edge
MIN_LIVE_CASINO_ROUNDS_FOR_FLAG = 5


def flag_live_casino_advantage(player_features: pd.DataFrame) -> pd.Series:
    """
    Flags players who show BOTH signals of the mechanism at once --
    win rate significantly above baseline (proportion z-test,
    Yates-corrected, weighted by each player's own sample size) AND
    stake elevated specifically on winning rounds (top quartile of
    live_casino_stake_win_loss_ratio, calibrated via grid search --
    see LIVE_CASINO_STAKE_RATIO_PERCENTILE) -- not either alone. Same
    principle as flag_botting_pattern(): a single signal is noisy
    even well-calibrated, but the intersection of two correlated,
    mechanism-grounded signals is rare enough by chance to separate
    cleanly. Requiring both instead of one is the direct fix for the
    fact this rule used to be the single most expensive flag in the
    project (42 false positives on the first version) -- the
    correlated second axis was missing, not just a wrong threshold.

    Returns
    -------
    pd.Series of bool, indexed like player_features.
    """
    eligible = player_features["total_live_casino_rounds"] >= MIN_LIVE_CASINO_ROUNDS_FOR_FLAG

    total_rounds = player_features.loc[eligible, "total_live_casino_rounds"].sum()
    total_wins = (
        player_features.loc[eligible, "live_casino_win_rate"]
        * player_features.loc[eligible, "total_live_casino_rounds"]
    ).sum()
    p0 = total_wins / total_rounds

    n = player_features["total_live_casino_rounds"]
    p_hat = player_features["live_casino_win_rate"]
    standard_error = np.sqrt(p0 * (1 - p0) / n.replace(0, np.nan))
    z_score = ((p_hat - p0).abs() - 1 / (2 * n)) / standard_error
    win_rate_flag = eligible & (p_hat > p0) & (z_score >= LIVE_CASINO_Z_THRESHOLD)

    stake_ratio_threshold = player_features.loc[eligible, "live_casino_stake_win_loss_ratio"].quantile(
        LIVE_CASINO_STAKE_RATIO_PERCENTILE
    )
    stake_ratio_flag = eligible & (player_features["live_casino_stake_win_loss_ratio"] >= stake_ratio_threshold)

    return win_rate_flag & stake_ratio_flag


def compute_risk_score(player_features: pd.DataFrame, bets_df: pd.DataFrame) -> pd.DataFrame:
    """
    Combines the 6 independent rule-based flags into risk_score
    (count of rules triggered, 0-6) and risk_category -- binary
    ("High Risk" if ANY rule fired, else "Low Risk"), not a 3-tier
    split: with only 6 specific, high-precision detectors (each aimed
    at one exact pattern, not a noisy weak signal), inventing extra
    gradations would mean picking a middle threshold without real
    basis -- same principle as the risk_category decision from the
    start of the project. risk_score stays as a secondary priority
    signal for triage within "High Risk".

    hedge_betting_pattern (the individual signal) was dropped from
    this score on 2026-08-16 after check_hedge_pattern_redundancy()
    (evaluation/evaluate.py) confirmed 0 hedge_betting players were
    caught by it that hedge_betting_rings didn't already catch --
    pure false-positive cost (7 of 21 false positives) with zero
    unique recall. The function itself stays defined in this module,
    unused here, as the documented history of that investigation.

    bets_df is needed (not just player_features) because
    flag_hedge_betting_rings() is relational -- it groups across
    players, not within one player's own aggregated behavior.

    Returns
    -------
    pd.DataFrame: player_id, the 6 individual flags (kept for
    explainability -- a Fraud Agent needs to see WHICH rule fired),
    risk_score, risk_category.
    """
    device_flag = flag_device_anomaly(player_features)
    cpf_flag = flag_cpf_mismatch(player_features)
    botting_flag = flag_botting_pattern(player_features)
    hedge_rings_flag = flag_hedge_betting_rings(bets_df, player_features["player_id"])
    ip_flag = flag_ip_anomaly(player_features)
    live_casino_flag = flag_live_casino_advantage(player_features)

    risk_score = (
        device_flag.astype(int) + cpf_flag.astype(int) + botting_flag.astype(int)
        + hedge_rings_flag.astype(int) + ip_flag.astype(int) + live_casino_flag.astype(int)
    )
    risk_category = pd.Series(
        np.where(risk_score > 0, "High Risk", "Low Risk"), index=player_features.index
    )

    return pd.DataFrame({
        "player_id": player_features["player_id"],
        "device_anomaly": device_flag,
        "ip_anomaly": ip_flag,
        "cpf_mismatch": cpf_flag,
        "botting_pattern": botting_flag,
        "hedge_betting_rings": hedge_rings_flag,
        "live_casino_advantage": live_casino_flag,
        "risk_score": risk_score,
        "risk_category": risk_category,
    })

if __name__ == "__main__":
    import os
    import duckdb

    from entropy import compute_timing_entropy, compute_stake_entropy

    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DB_PATH = os.path.join(BASE_DIR, "..", "processing", "warehouse.duckdb")
    DATA_DIR = os.path.join(BASE_DIR, "..", "data")

    con = duckdb.connect(DB_PATH, read_only=True)
    player_features = con.sql("SELECT * FROM player_features").df()
    con.close()

    bets_df = pd.read_parquet(os.path.join(DATA_DIR, "sportsbook_bets.parquet"))
    timing_entropy = compute_timing_entropy(bets_df)
    stake_entropy = compute_stake_entropy(bets_df)

    player_features = player_features.set_index("player_id")
    player_features["timing_entropy"] = timing_entropy
    player_features["stake_entropy"] = stake_entropy
    player_features = player_features.reset_index()

    risk_df = compute_risk_score(player_features, bets_df)

    print("risk_category distribution:\n", risk_df["risk_category"].value_counts(), "\n")
    print("risk_score distribution:\n", risk_df["risk_score"].value_counts().sort_index(), "\n")

    labeled = risk_df.merge(player_features[["player_id", "fraud_type", "is_fraud"]], on="player_id")
    high_risk = labeled["risk_category"] == "High Risk"

    for fraud_type in ["linked_accounts", "hedge_betting", "identity_fraud", "professionalized_botting", "live_casino_advantage"]:
        type_mask = labeled["fraud_type"] == fraud_type
        print(
            f"{fraud_type} -- recall: {high_risk[type_mask].mean():.3f} "
            f"({high_risk[type_mask].sum()}/{type_mask.sum()})"
        )

    # Individual vs. relational comparison for hedge_betting specifically --
    # shows how much the group-level signal improves over the weak
    # individual one (see Notion Log de decisoes). hedge_betting_pattern
    # was dropped from risk_score on 2026-08-16 (zero unique recall,
    # confirmed by check_hedge_pattern_redundancy() in evaluate.py) --
    # computed directly here, not from risk_df, purely to keep this
    # historical comparison visible.
    hedge_pattern_flag = flag_hedge_betting_pattern(player_features)
    hedge_mask = labeled["fraud_type"] == "hedge_betting"
    print(
        "\nhedge_betting -- individual pattern recall:", hedge_pattern_flag[hedge_mask].mean(),
        "| relational rings recall:", labeled.loc[hedge_mask, "hedge_betting_rings"].mean()
    )

    fp_rate = high_risk[~labeled["is_fraud"]].mean()
    overall_recall = high_risk[labeled["is_fraud"]].mean()
    precision = labeled.loc[high_risk, "is_fraud"].mean()
    f1_score = 2 * (precision * overall_recall) / (precision + overall_recall)
    print(f"\nOverall recall (any fraud_type): {overall_recall:.3f} | false positive rate: {fp_rate:.4f}")
    print(f"Precision (of flagged, % actually fraud): {precision:.3f}")
    print(f"F1-score (harmonic mean of precision and recall): {f1_score:.3f}\n")

    con = duckdb.connect(DB_PATH)
    con.execute("CREATE OR REPLACE TABLE risk_scores AS SELECT * FROM risk_df")
    con.close()
    print("risk_scores table written to warehouse.duckdb")

