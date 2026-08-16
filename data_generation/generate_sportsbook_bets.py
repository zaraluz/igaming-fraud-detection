"""
generate_sportsbook_bets.py

Phase 1: generate sportsbook bets placed during each session.
A bet belongs to a session (not directly to a player) — it's how we
know which device/IP was used when the bet happened.
"""

import math
import uuid

import numpy as np
import pandas as pd

import config as cfg


# ---------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------
def _generate_stake(median: float, sigma: float, clip_range: tuple[float, float]) -> float:
    """
    Draw a stake from a log-normal distribution instead of uniform --
    most bets are small, occasional bets are large, matching real
    bettor behavior far better than a flat range.

    `median` is the log-normal's median (not mean) -- the value where
    half of draws fall below and half above. `clip_range` caps the
    result so an extreme tail draw never produces an unrealistic
    stake.

    Generic on purpose: reused for both sportsbook and casino stakes
    (and by inject_fraud.py's hedge betting) with different
    median/sigma/clip parameters, instead of writing this logic twice.
    """
    mean_log = math.log(median)
    raw_stake = cfg.rng.lognormal(mean=mean_log, sigma=sigma)
    clipped = min(max(raw_stake, clip_range[0]), clip_range[1])
    return round(float(clipped), 2)


def _generate_odds(bet_type: str) -> float:
    """Draw an odds value appropriate for the bet type."""
    if bet_type == "multiple":
        low, high = cfg.ODDS_RANGE_MULTIPLE
    else:
        low, high = cfg.ODDS_RANGE_SINGLE
    return round(float(cfg.rng.uniform(low, high)), 2)


def _index_events_by_sport(events_df: pd.DataFrame) -> dict[str, dict[str, np.ndarray]]:
    """
    Group events by sport ahead of the main loop.

    With ~101k bets and only cfg.N_EVENTS events, re-filtering the
    full events_df per bet would mean millions of redundant row
    comparisons -- this turns event selection into a dict lookup
    followed by a small numpy window filter instead.
    """
    return {
        sport: {
            "event_id": sport_events["event_id"].to_numpy(),
            "event_datetime": sport_events["event_datetime"].to_numpy(),
        }
        for sport, sport_events in events_df.groupby("sport")
    }


def _select_event_id(
    events_by_sport: dict[str, dict[str, np.ndarray]],
    sport: str,
    placed_at: pd.Timestamp,
    window_days: int = 7,
) -> str:
    """
    Pick an event_id for `sport` whose event_datetime falls within
    `window_days` of placed_at -- models a bettor wagering on a match
    happening around now. Falls back to any event of that sport if the
    window is empty, so a bet is never left without an event.
    """
    sport_events = events_by_sport[sport]
    window_start = np.datetime64(placed_at - pd.Timedelta(days=window_days))
    window_end = np.datetime64(placed_at + pd.Timedelta(days=window_days))
    event_datetimes = sport_events["event_datetime"]
    in_window = (event_datetimes >= window_start) & (event_datetimes <= window_end)
    candidate_ids = sport_events["event_id"][in_window] if in_window.any() else sport_events["event_id"]
    return cfg.rng.choice(candidate_ids)


def _resolve_bet(stake: float, odds: float, margin: float) -> tuple[str, float]:
    """
    Void/cashout are fixed, odds-independent rates (operational
    events). Win/loss is tied to the odds plus a house margin --
    this is what produces a positive GGR on average.

    margin is now a parameter instead of reading cfg.HOUSE_MARGIN
    directly -- it varies per sport and market (config.py Part 17),
    so the caller computes it per bet and passes it in here.
    """
    roll = cfg.rng.random()
    if roll < cfg.VOID_RATE:
        return "void", stake
    if roll < cfg.VOID_RATE + cfg.CASHOUT_RATE:
        cashout_multiplier = cfg.rng.uniform(0.5, 1.5)
        payout = round(stake * (1 - margin) * cashout_multiplier, 2)
        return "cashout", payout
    win_probability = min(max((1 / odds) * (1 - margin), 0.0), 1.0)
    if cfg.rng.random() < win_probability:
        return "won", round(stake * odds, 2)
    return "lost", 0.0


# ---------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------
def generate_sportsbook_bets(sessions_df: pd.DataFrame, events_df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate sportsbook bets placed during each session, each one
    linked to a real event from `events_df`. sport is chosen first,
    then an event of that sport is selected from events_df -- this
    keeps event.sport and bet.sport always consistent, without the
    event dictating the sport (that's the opposite flow used in
    inject_fraud.py's _inject_hedge_betting, which picks the event
    first and derives sport from it).

    Returns
    -------
    pd.DataFrame with columns:
        bet_id, session_id, player_id, event_id, sport, bet_type,
        market, odds, stake, payout, ggr, status, is_live, placed_at
    """
    events_by_sport = _index_events_by_sport(events_df)

    records = []
    for session in sessions_df.itertuples():
        n_bets = int(cfg.rng.integers(*cfg.BETS_PER_SESSION_RANGE))
        session_span_seconds = max(
            (session.session_end - session.session_start).total_seconds(), 1
        )
        for _ in range(n_bets):
            placed_at = session.session_start + pd.Timedelta(
                seconds=int(cfg.rng.uniform(0, session_span_seconds))
            )
            sport = cfg.rng.choice(cfg.SPORTS)
            event_id = _select_event_id(events_by_sport, sport, placed_at)
            market = cfg.rng.choice(cfg.MARKETS, p=cfg.MARKET_WEIGHTS)
            margin = cfg.HOUSE_MARGIN_BY_SPORT[sport] + cfg.MARKET_MARGIN_ADJUSTMENT[market]
            bet_type = cfg.rng.choice(cfg.BET_TYPES, p=cfg.BET_TYPE_WEIGHTS)
            odds = _generate_odds(bet_type)
            stake = _generate_stake(cfg.STAKE_LOGNORMAL_MEDIAN, cfg.STAKE_LOGNORMAL_SIGMA, cfg.STAKE_RANGE)
            status, payout = _resolve_bet(stake, odds, margin)
            ggr = round(stake - payout, 2)
            records.append({
                "bet_id": str(uuid.uuid4()),
                "session_id": session.session_id,
                "player_id": session.player_id,
                "event_id": event_id,
                "sport": sport,
                "bet_type": bet_type,
                "market": market,
                "odds": odds,
                "stake": stake,
                "payout": payout,
                "ggr": ggr,
                "status": status,
                "is_live": bool(cfg.rng.random() < cfg.IS_LIVE_RATE),
                "placed_at": placed_at,
            })
    return pd.DataFrame(records)


if __name__ == "__main__":
    from generate_events import generate_events
    from generate_players import generate_players
    from generate_sessions import generate_sessions

    events_df = generate_events()
    players_df = generate_players()
    sessions_df = generate_sessions(players_df)
    bets_df = generate_sportsbook_bets(sessions_df, events_df)

    print(bets_df.head(), "\n")
    print(bets_df.info(), "\n")
    print("Total bets:", len(bets_df))
    print("Bet type distribution:\n", bets_df["bet_type"].value_counts(normalize=True), "\n")
    print("Status distribution:\n", bets_df["status"].value_counts(normalize=True), "\n")
    print("Average GGR per bet:", bets_df["ggr"].mean())
    print("Total GGR:", bets_df["ggr"].sum())
