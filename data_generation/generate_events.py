"""
generate_events.py

Phase 1: generate the pool of sporting events that sportsbook bets
attach to. This is a "fixture list" -- generated once, independent of
players/sessions -- so bets (and hedge-betting fraud) can link to a
real shared event_id instead of approximating same-match coincidence
via sport + timing + stake (see inject_fraud.py, _inject_hedge_betting).
"""

import uuid
from datetime import datetime, timedelta

import pandas as pd

import config as cfg

# ---------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------
def _random_event_datetime(days_back: int) -> datetime:
    """
    Return a random datetime within the last `days_back` days.

    Same spread pattern as _random_registration_date in
    generate_players.py, applied to fixtures instead of accounts.
    """
    delta_days = int(cfg.rng.integers(0, days_back))
    delta_seconds = int(cfg.rng.integers(0, 86400))
    return datetime.now() - timedelta(days=delta_days, seconds=delta_seconds)


# ---------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------
def generate_events(n_events: int = cfg.N_EVENTS) -> pd.DataFrame:
    """
    Generate the pool of sporting events available for bets to attach
    to. Independent of players/sessions/bets -- a fixture list, not a
    per-player construct.

    Returns
    -------
    pd.DataFrame with columns:
        event_id, sport, event_datetime
    """
    records = []

    for _ in range(n_events):
        records.append({
            "event_id": str(uuid.uuid4()),
            "sport": cfg.rng.choice(cfg.SPORTS),
            "event_datetime": _random_event_datetime(cfg.EVENT_DAYS_BACK),
        })

    return pd.DataFrame(records)

if __name__ == "__main__":
    df = generate_events()
    print(df.head(), "\n")
    print(df.info(), "\n")
    print("Sport distribution:\n", df["sport"].value_counts(normalize=True), "\n")
    print("Earliest event:", df["event_datetime"].min())
    print("Latest event:", df["event_datetime"].max())
