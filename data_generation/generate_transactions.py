"""
generate_transactions.py

Phase 1: generate deposit/withdrawal transactions for each player.
Unlike bets and rounds, transactions belong directly to the player
(not to a session) -- moving money in/out of the wallet isn't tied
to a specific gaming visit.
"""

import uuid
from datetime import datetime, timedelta

import pandas as pd

import config as cfg


# ---------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------
def _build_transaction_record(player_id: str, transaction_type: str, amount: float, created_at) -> dict:
    """
    Build one transaction row with consistent payment_method/status/
    CPF-match randomization, regardless of whether this transaction
    came from the organic deposit/withdrawal skeleton or was inferred
    as a wallet-balance reconciliation deposit.
    """
    return {
        "transaction_id": str(uuid.uuid4()),
        "player_id": player_id,
        "transaction_type": transaction_type,
        "amount": round(amount, 2),
        "payment_method": cfg.rng.choice(cfg.PAYMENT_METHODS, p=cfg.PAYMENT_METHOD_WEIGHTS),
        "status": cfg.rng.choice(cfg.TRANSACTION_STATUS, p=cfg.TRANSACTION_STATUS_WEIGHTS),
        "bank_account_cpf_match": bool(cfg.rng.random() < cfg.CPF_MATCH_RATE),
        "created_at": created_at,
    }

def generate_transactions(
    players_df: pd.DataFrame,
    bets_df: pd.DataFrame,
    rounds_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Generate deposit/withdrawal transactions for every player, with
    wallet balance consistency enforced across the player's full
    timeline of deposits, withdrawals, bets, and casino rounds.

    Approach (see Log de decisões, "Saldo de carteira: Opção 3"):
    generate the usual random deposit/withdrawal skeleton, then merge
    it with the cash effects of every bet/round (stake out, payout
    in) into one chronological timeline per player. Walking that
    timeline: withdrawals are capped at the available balance, and
    whenever a stake would require more money than the player has,
    a reconciliation deposit is inserted right there -- inferring the
    deposit that must have happened for that bet to be possible.

    Returns
    -------
    pd.DataFrame with columns:
        transaction_id, player_id, transaction_type, amount,
        payment_method, status, bank_account_cpf_match, created_at
    """
    records = []

    # Group bets/rounds by player ahead of the main loop -- with ~1.5k
    # players, re-filtering the full bets_df/rounds_df per player would
    # mean re-scanning both tables 1.5k times each (see
    # _index_events_by_sport() in generate_sportsbook_bets.py for the
    # same pattern). Not every player has bets/rounds, so a missing
    # group falls back to an empty frame instead of raising KeyError.
    bets_by_player = bets_df.groupby("player_id")
    rounds_by_player = rounds_df.groupby("player_id")
    empty_bets = bets_df.iloc[0:0]
    empty_rounds = rounds_df.iloc[0:0]

    for player in players_df.itertuples():
        player_id = player.player_id
        days_active = max((datetime.now() - player.account_created_at).days, 1)

        # organic deposit/withdrawal skeleton
        n_transactions = int(cfg.rng.integers(*cfg.TRANSACTIONS_PER_PLAYER_RANGE))
        events = []
        for _ in range(n_transactions):
            kind = cfg.rng.choice(cfg.TRANSACTION_TYPES, p=cfg.DEPOSIT_VS_WITHDRAWAL_WEIGHTS)
            amount_range = cfg.DEPOSIT_AMOUNT_RANGE if kind == "deposit" else cfg.WITHDRAWAL_AMOUNT_RANGE
            amount = round(float(cfg.rng.uniform(*amount_range)), 2)
            timestamp = player.account_created_at + timedelta(days=int(cfg.rng.integers(0, days_active)))
            events.append({"timestamp": timestamp, "kind": kind, "amount": amount})

        # cash effects from this player's bets and casino rounds
        player_bets = bets_by_player.get_group(player_id) if player_id in bets_by_player.groups else empty_bets
        player_rounds = rounds_by_player.get_group(player_id) if player_id in rounds_by_player.groups else empty_rounds

        for bet in player_bets.itertuples():
            events.append({"timestamp": bet.placed_at, "kind": "stake_out", "amount": bet.stake})
            if bet.payout > 0:
                events.append({"timestamp": bet.placed_at, "kind": "payout_in", "amount": bet.payout})
        for round_ in player_rounds.itertuples():
            events.append({"timestamp": round_.played_at, "kind": "stake_out", "amount": round_.stake})
            if round_.payout > 0:
                events.append({"timestamp": round_.played_at, "kind": "payout_in", "amount": round_.payout})

        # walk the merged timeline chronologically, tracking balance
        events.sort(key=lambda e: e["timestamp"])
        running_balance = 0.0

        for event in events:
            if event["kind"] == "deposit":
                running_balance += event["amount"]
                records.append(_build_transaction_record(player_id, "deposit", event["amount"], event["timestamp"]))

            elif event["kind"] == "withdrawal":
                if running_balance <= 0:
                    continue
                amount = min(event["amount"], running_balance)
                running_balance -= amount
                records.append(_build_transaction_record(player_id, "withdrawal", amount, event["timestamp"]))

            elif event["kind"] == "stake_out":
                shortfall = event["amount"] - running_balance
                if shortfall > 0:
                    top_up = max(shortfall, round(float(cfg.rng.uniform(*cfg.DEPOSIT_AMOUNT_RANGE)), 2))
                    running_balance += top_up
                    records.append(_build_transaction_record(player_id, "deposit", top_up, event["timestamp"]))
                running_balance -= event["amount"]

            elif event["kind"] == "payout_in":
                running_balance += event["amount"]

    return pd.DataFrame(records)

if __name__ == "__main__":
    from generate_events import generate_events
    from generate_players import generate_players
    from generate_sessions import generate_sessions
    from generate_sportsbook_bets import generate_sportsbook_bets
    from generate_casino_rounds import generate_casino_rounds

    events_df = generate_events()
    players_df = generate_players()
    sessions_df = generate_sessions(players_df)
    bets_df = generate_sportsbook_bets(sessions_df, events_df)
    rounds_df = generate_casino_rounds(sessions_df)

    transactions_df = generate_transactions(players_df, bets_df, rounds_df)

    print(transactions_df.head(), "\n")
    print(transactions_df.info(), "\n")
    print("Total transactions:", len(transactions_df))
    print("Type distribution:\n", transactions_df["transaction_type"].value_counts(normalize=True), "\n")
    print("Status distribution:\n", transactions_df["status"].value_counts(normalize=True), "\n")
    print("CPF match rate (actual):", transactions_df["bank_account_cpf_match"].mean())
    print("Total deposited:", transactions_df[transactions_df["transaction_type"] == "deposit"]["amount"].sum())
    print("Total withdrawn:", transactions_df[transactions_df["transaction_type"] == "withdrawal"]["amount"].sum())

    # Wallet balance sanity check: replay deposits/withdrawals together
    # with bet/round net cash effects (payout - stake) and confirm the
    # running balance never goes meaningfully negative for any player.
    txn_events = transactions_df[["player_id", "created_at", "transaction_type", "amount"]].copy()
    txn_events["signed_amount"] = txn_events["amount"].where(
        txn_events["transaction_type"] == "deposit", -txn_events["amount"]
    )

    bet_events = bets_df[["player_id", "placed_at", "stake", "payout"]].rename(columns={"placed_at": "created_at"})
    bet_events["signed_amount"] = bet_events["payout"] - bet_events["stake"]

    round_events = rounds_df[["player_id", "played_at", "stake", "payout"]].rename(columns={"played_at": "created_at"})
    round_events["signed_amount"] = round_events["payout"] - round_events["stake"]

    all_events = pd.concat([
        txn_events[["player_id", "created_at", "signed_amount"]],
        bet_events[["player_id", "created_at", "signed_amount"]],
        round_events[["player_id", "created_at", "signed_amount"]],
    ]).sort_values(["player_id", "created_at"], kind="mergesort")

    all_events["running_balance"] = all_events.groupby("player_id")["signed_amount"].cumsum()
    print("\nMinimum running balance across all players (should be ~0 or positive):", all_events["running_balance"].min())