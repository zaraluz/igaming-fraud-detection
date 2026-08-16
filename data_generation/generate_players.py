"""
generate_players.py

Phase 1: generate the baseline population of players (accounts).
Every player generated here is legitimate — fraud rings are injected
later, in a separate step (inject_fraud.py).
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
def _random_registration_date(days_back: int = 365) -> datetime:
    """Return a random datetime within the last `days_back` days."""
    delta_days = int(cfg.rng.integers(0, days_back))
    delta_seconds = int(cfg.rng.integers(0, 86400))
    return datetime.now() - timedelta(days=delta_days, seconds=delta_seconds)

# ---------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------
def generate_players(n_players: int = cfg.N_PLAYERS) -> pd.DataFrame:
    """
    Generate a baseline population of players.

    Returns
    -------
    pd.DataFrame with columns:
        player_id, username, country, currency, registration_device_id,
        registration_ip, is_test_account, account_created_at,
        kyc_status, is_self_excluded, is_fraud, fraud_type
    """
    records = []

    for _ in range(n_players):
        records.append({
            "player_id": str(uuid.uuid4()),
            "username": fake.unique.user_name(),
            "country": cfg.rng.choice(cfg.COUNTRIES, p=cfg.COUNTRY_WEIGHTS),
            "currency": cfg.CURRENCY,
            "registration_device_id": str(uuid.uuid4()),
            "registration_ip": fake.ipv4(),
            "is_test_account": False,
            "account_created_at": _random_registration_date(),
            "kyc_status": cfg.rng.choice(cfg.KYC_STATUSES, p=cfg.KYC_STATUS_WEIGHTS),
            "is_self_excluded": bool(cfg.rng.random() < cfg.SELF_EXCLUSION_RATE),
            # Ground truth fields -- NEVER used by the detection layer.
            "is_fraud": False,
            "fraud_type": None,
        })

    return pd.DataFrame(records)

if __name__ == "__main__":
    df = generate_players()
    print(df.head(), "\n")
    print(df.info(), "\n")
    print("Country distribution:\n", df["country"].value_counts(normalize=True), "\n")
    print("KYC status distribution:\n", df["kyc_status"].value_counts(normalize=True), "\n")
    print("Self-excluded rate:", df["is_self_excluded"].mean())
