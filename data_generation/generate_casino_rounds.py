"""
generate_casino_rounds.py

Phase 1: generate casino rounds (slots, live casino, crash, table
games) played during each session. Unlike sportsbook bets, there's
no "odds" here -- payout is driven by the game's RTP (Return To
Player), the standard industry metric for how casino games pay out.
"""

import uuid
import pandas as pd
import config as cfg
from generate_sportsbook_bets import _generate_stake

# ---------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------
def _resolve_round(stake: float, rtp: float) -> float:
    """
    rtp is now a parameter instead of reading cfg.CASINO_RTP directly
    -- it varies per game_type (config.py Part 18), so the caller
    looks it up and passes it in here.
    """
    is_win = cfg.rng.random() < cfg.CASINO_WIN_RATE
    if not is_win:
        return 0.0
    average_multiplier = rtp / cfg.CASINO_WIN_RATE
    multiplier = cfg.rng.exponential(scale=average_multiplier)
    return round(stake * multiplier, 2)

# ---------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------
def generate_casino_rounds(sessions_df: pd.DataFrame) -> pd.DataFrame:
    records = []
    for session in sessions_df.itertuples():
        n_rounds = int(cfg.rng.integers(*cfg.ROUNDS_PER_SESSION_RANGE))
        session_span_seconds = max(
            (session.session_end - session.session_start).total_seconds(), 1
        )
        for _ in range(n_rounds):
            game_type = cfg.rng.choice(cfg.CASINO_GAME_TYPES)
            rtp = cfg.RTP_BY_GAME_TYPE[game_type]
            stake = _generate_stake(
                cfg.CASINO_STAKE_LOGNORMAL_MEDIAN, cfg.CASINO_STAKE_LOGNORMAL_SIGMA, cfg.CASINO_STAKE_RANGE
            )
            payout = _resolve_round(stake, rtp)
            ggr = round(stake - payout, 2)
            played_at = session.session_start + pd.Timedelta(
                seconds=int(cfg.rng.uniform(0, session_span_seconds))
            )
            records.append({
                "round_id": str(uuid.uuid4()),
                "session_id": session.session_id,
                "player_id": session.player_id,
                "provider": cfg.rng.choice(cfg.CASINO_PROVIDERS),
                "game_type": game_type,
                "stake": stake,
                "payout": payout,
                "ggr": ggr,
                "played_at": played_at,
            })
    return pd.DataFrame(records)

if __name__ == "__main__":
    from generate_players import generate_players
    from generate_sessions import generate_sessions

    players_df = generate_players()
    sessions_df = generate_sessions(players_df)
    rounds_df = generate_casino_rounds(sessions_df)

    print(rounds_df.head(), "\n")
    print(rounds_df.info(), "\n")
    print("Total rounds:", len(rounds_df))
    print("Game type distribution:\n", rounds_df["game_type"].value_counts(normalize=True), "\n")
    print("Average GGR per round:", rounds_df["ggr"].mean())
    print("Total GGR:", rounds_df["ggr"].sum())
    print("Actual RTP (payout/stake):", rounds_df["payout"].sum() / rounds_df["stake"].sum())