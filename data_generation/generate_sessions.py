"""
generate_sessions.py

Phase 1: generate gaming sessions for each player.
A session is one "visit" to the platform, from login until the
player leaves. Bets and casino rounds happen inside a session, not
directly attached to a player.
"""

import uuid
from datetime import datetime, timedelta

import pandas as pd
from faker import Faker

import config as cfg

fake = Faker("pt_BR")

# ---------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------
def _session_device_and_ip(player_row) -> tuple[str, str]:
    """
    Decide the device_id and ip_address for a single session.

    Most sessions reuse the player's registration device (normal
    behavior). A minority generate a brand-new device (player used a
    different phone/browser -- still legitimate). IP is always freshly
    generated, since it's naturally noisier than device.

    Note: player_row is a namedtuple from itertuples(), not a pd.Series
    -- itertuples() doesn't produce a reusable static type, so no type
    hint on the parameter itself.
    """
    if cfg.rng.random() < cfg.DEVICE_REUSE_RATE:
        device_id = player_row.registration_device_id
    else:
        device_id = str(uuid.uuid4())
    ip_address = fake.ipv4()
    return device_id, ip_address

# ---------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------
def generate_sessions(players_df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate gaming sessions for every player in players_df.

    Returns
    -------
    pd.DataFrame with columns:
        session_id, player_id, device_id, ip_address,
        session_start, session_end
    """
    records = []

    for player in players_df.itertuples():
        n_sessions = int(cfg.rng.integers(*cfg.SESSIONS_PER_PLAYER_RANGE))
        days_active = max((datetime.now() - player.account_created_at).days, 1)

        for _ in range(n_sessions):
            device_id, ip_address = _session_device_and_ip(player)

            session_start = player.account_created_at + timedelta(
                days=int(cfg.rng.integers(0, days_active))
            )
            duration_minutes = int(cfg.rng.integers(*cfg.SESSION_DURATION_MINUTES_RANGE))
            session_end = session_start + timedelta(minutes=duration_minutes)

            records.append({
                "session_id": str(uuid.uuid4()),
                "player_id": player.player_id,
                "device_id": device_id,
                "ip_address": ip_address,
                "session_start": session_start,
                "session_end": session_end,
            })

    return pd.DataFrame(records)

if __name__ == "__main__":
    from generate_players import generate_players

    players_df = generate_players()
    sessions_df = generate_sessions(players_df)

    print(sessions_df.head(), "\n")
    print(sessions_df.info(), "\n")
    print("Sessions per player (avg):", len(sessions_df) / len(players_df))
    print("Device reuse rate (actual):", (sessions_df["device_id"] == sessions_df["player_id"].map(
        players_df.set_index("player_id")["registration_device_id"]
    )).mean())
    