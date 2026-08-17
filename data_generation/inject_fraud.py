"""
inject_fraud.py

Phase 1 (final step): inject fraud rings into the already-generated
dataset. This does NOT create new base data -- it selects a subset of
existing players and mutates their existing sessions/bets/transactions
to exhibit specific fraud patterns, then labels them (is_fraud,
fraud_type) as ground truth for later evaluation.

Each fraud pattern lives in its own function, mirroring a distinct
real-world scheme rather than one monolithic "make it look fraudulent"
routine -- this keeps each pattern independently testable and
explainable on its own terms.
"""

import uuid

import pandas as pd
from faker import Faker

import config as cfg
from generate_sportsbook_bets import _generate_odds

fake = Faker("pt_BR")

# ---------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------
def _select_fraud_players(players_df: pd.DataFrame) -> dict:
    """
    Decide which players participate in fraud, and organize them by
    fraud_type. linked_accounts and hedge_betting need small groups
    ("rings") of colluding accounts; identity_fraud acts alone, so
    each of its players gets its own ring of size 1.

    For linked_accounts/hedge_betting, ring sizes are drawn randomly
    from FRAUD_RING_SIZE_RANGE and don't necessarily divide the pool
    evenly -- if fewer than the minimum ring size is left over at the
    tail, those players are folded into the last ring instead of
    forming their own degenerate ring of size 1 (collusion requires
    at least FRAUD_RING_SIZE_RANGE[0] accounts by definition -- a
    ring of one isn't a coordinated pattern).

    Returns
    -------
    dict mapping fraud_type -> list of rings, where each ring is a
    list of player_id strings.
    """
    all_player_ids = players_df["player_id"].to_numpy()
    n_fraud_players = int(len(all_player_ids) * cfg.FRAUD_RATE)
    fraud_player_ids = cfg.rng.choice(all_player_ids, size=n_fraud_players, replace=False)

    fraud_type_assignment = cfg.rng.choice(
        cfg.FRAUD_TYPES, size=n_fraud_players, p=cfg.FRAUD_TYPE_WEIGHTS
    )

    rings_by_type = {fraud_type: [] for fraud_type in cfg.FRAUD_TYPES}
    min_ring_size, max_ring_size = cfg.FRAUD_RING_SIZE_RANGE

    for fraud_type in cfg.FRAUD_TYPES:
        type_player_ids = fraud_player_ids[fraud_type_assignment == fraud_type]

        if fraud_type in ("identity_fraud", "professionalized_botting", "live_casino_advantage"):
            rings_by_type[fraud_type] = [[pid] for pid in type_player_ids]
        else:
            i = 0
            while i < len(type_player_ids):
                remaining = len(type_player_ids) - i
                if remaining < min_ring_size:
                    # Too few players left over to form a proper ring --
                    # fold them into the ring just built instead of
                    # creating a sub-minimum one.
                    if rings_by_type[fraud_type]:
                        rings_by_type[fraud_type][-1].extend(type_player_ids[i:])
                    else:
                        rings_by_type[fraud_type].append(list(type_player_ids[i:]))
                    break
                ring_size = int(cfg.rng.integers(min_ring_size, max_ring_size))
                ring = list(type_player_ids[i:i + ring_size])
                rings_by_type[fraud_type].append(ring)
                i += ring_size

    return rings_by_type

def _inject_linked_accounts(sessions_df: pd.DataFrame, rings: list[list[str]]) -> pd.DataFrame:
    """
    For each ring, force every member's sessions to reuse a single
    shared device_id -- modeling the real-world signal: multiple
    distinct accounts, same physical device. Same treatment for
    ip_address: a single shared_ip per ring, modeling the same
    accounts also connecting from the same network.

    shared_device_id and shared_ip are both brand-new values, never
    the real device/IP of any ring member -- the point is that all
    members now collide with EACH OTHER, not that the pattern matches
    any one member's original footprint.

    Returns a modified COPY of sessions_df; the original DataFrame
    passed in is left untouched (avoids surprising the caller with
    an unexpected side effect).
    """
    sessions_df = sessions_df.copy()

    for ring in rings:
        shared_device_id = str(uuid.uuid4())
        shared_ip = fake.ipv4()
        ring_mask = sessions_df["player_id"].isin(ring)
        sessions_df.loc[ring_mask, "device_id"] = shared_device_id
        sessions_df.loc[ring_mask, "ip_address"] = shared_ip

    return sessions_df

def _inject_hedge_betting(
    bets_df: pd.DataFrame, events_df: pd.DataFrame, rings: list[list[str]]
) -> tuple[pd.DataFrame, set[str]]:
    """
    For each ring, anchor every member's forced bet to the same real
    event from events_df -- true same-match linkage between colluding
    accounts, not an approximation via sport + timing + stake
    correlation (see Backlog, "Trinca acoplada").

    A ring member with zero sportsbook bets has nothing to overwrite
    and is silently skipped (rare -- a player with very few sessions
    can end up with no bets at all). injected_players tracks who
    actually received the pattern, so the caller can label ground
    truth only where real signal exists, instead of labeling the
    whole ring blindly.

    Returns
    -------
    (modified COPY of bets_df, set of player_ids actually injected)
    """
    bets_df = bets_df.copy()
    injected_players: set[str] = set()
    for ring in rings:
        event = events_df.iloc[cfg.rng.integers(0, len(events_df))]
        market = cfg.rng.choice(cfg.MARKETS, p=cfg.MARKET_WEIGHTS)
        margin = cfg.HOUSE_MARGIN_BY_SPORT[event.sport] + cfg.MARKET_MARGIN_ADJUSTMENT[market]
        shared_stake = round(float(cfg.rng.uniform(*cfg.STAKE_RANGE)), 2)
        for player_id in ring:
            player_bet_idx = bets_df.index[bets_df["player_id"] == player_id]
            if len(player_bet_idx) == 0:
                continue
            bet_idx = cfg.rng.choice(player_bet_idx)
            odds = _generate_odds("multiple")
            payout = round(shared_stake * (1 - margin) * 1.4, 2)
            offset_minutes = int(cfg.rng.integers(0, 10))
            bets_df.loc[bet_idx, "event_id"] = event.event_id
            bets_df.loc[bet_idx, "sport"] = event.sport
            bets_df.loc[bet_idx, "market"] = market
            bets_df.loc[bet_idx, "bet_type"] = "multiple"
            bets_df.loc[bet_idx, "odds"] = odds
            bets_df.loc[bet_idx, "stake"] = shared_stake
            bets_df.loc[bet_idx, "status"] = "cashout"
            bets_df.loc[bet_idx, "payout"] = payout
            bets_df.loc[bet_idx, "ggr"] = round(shared_stake - payout, 2)
            bets_df.loc[bet_idx, "placed_at"] = event.event_datetime + pd.Timedelta(minutes=offset_minutes)
            injected_players.add(player_id)
    return bets_df, injected_players

def _resolve_botting_bet(stake: float, odds: float, margin: float) -> tuple[str, float]:
    """
    Same win/loss math as _resolve_bet(), but with an extra win
    probability boost on top of the fair (1-margin) baseline -- the
    statistical edge a professionalized bot is built to exploit. No
    void/cashout branch: a bot fires bet after bet without pauses or
    early cashouts, every injected bet resolves win or lose.
    """
    win_probability = min(max((1 / odds) * (1 - margin) + cfg.BOTTING_WIN_RATE_BOOST, 0.0), 1.0)
    if cfg.rng.random() < win_probability:
        return "won", round(stake * odds, 2)
    return "lost", 0.0


def _inject_professionalized_botting(
    bets_df: pd.DataFrame, rings: list[list[str]]
) -> tuple[pd.DataFrame, set[str]]:
    """
    For each (single-member) ring, overwrite a contiguous run of the
    player's own existing bets into a mechanical pattern: near-fixed
    time gaps (low timing entropy), a small fixed set of stake values
    (low stake entropy), and a win probability boosted above what the
    bet's own odds/margin imply (the edge a bot would be built to
    exploit). sport, market, odds, bet_type, and event_id are left
    untouched -- only timing, stake, and outcome change.

    The overwritten count is a FRACTION of the player's own total
    bets (BOTTING_OVERWRITE_FRACTION_RANGE), not a fixed count -- a
    fixed count dilutes unevenly depending on how much organic
    history a player already had, which showed up as a real detection
    gap (see Notion Log de decisões): players with a lot of organic
    history diluted the mechanical run enough to slip under the
    entropy thresholds. A floor (BOTTING_MIN_BETS_TO_OVERWRITE) keeps
    the run meaningful for players with very little history.

    One injected pattern validates all 3 Phase 3 detection signals at
    once (see Notion Log de decisões): timing entropy, stake entropy,
    and actual_win_rate vs. avg_implied_probability.

    A ring member with zero sportsbook bets has nothing to overwrite
    and is silently skipped (same reasoning as _inject_hedge_betting).
    injected_players tracks who actually received the pattern.

    Returns
    -------
    (modified COPY of bets_df, set of player_ids actually injected)
    """
    bets_df = bets_df.copy()
    injected_players: set[str] = set()

    for ring in rings:
        player_id = ring[0]
        player_bet_idx = bets_df.index[bets_df["player_id"] == player_id]
        if len(player_bet_idx) == 0:
            continue

        fraction = cfg.rng.uniform(*cfg.BOTTING_OVERWRITE_FRACTION_RANGE)
        n_to_overwrite = min(
            max(int(len(player_bet_idx) * fraction), cfg.BOTTING_MIN_BETS_TO_OVERWRITE),
            len(player_bet_idx),
        )
        chosen_idx = cfg.rng.choice(player_bet_idx, size=n_to_overwrite, replace=False)

        current_time = bets_df.loc[chosen_idx[0], "placed_at"]
        for bet_idx in chosen_idx:
            stake = float(cfg.rng.choice(cfg.BOTTING_STAKE_VALUES))
            sport = bets_df.loc[bet_idx, "sport"]
            market = bets_df.loc[bet_idx, "market"]
            odds = bets_df.loc[bet_idx, "odds"]
            margin = cfg.HOUSE_MARGIN_BY_SPORT[sport] + cfg.MARKET_MARGIN_ADJUSTMENT[market]
            status, payout = _resolve_botting_bet(stake, odds, margin)

            bets_df.loc[bet_idx, "placed_at"] = current_time
            bets_df.loc[bet_idx, "stake"] = stake
            bets_df.loc[bet_idx, "status"] = status
            bets_df.loc[bet_idx, "payout"] = payout
            bets_df.loc[bet_idx, "ggr"] = round(stake - payout, 2)

            jitter = int(cfg.rng.uniform(-cfg.BOTTING_INTERVAL_JITTER_SECONDS, cfg.BOTTING_INTERVAL_JITTER_SECONDS))
            current_time = current_time + pd.Timedelta(seconds=cfg.BOTTING_BET_INTERVAL_SECONDS + jitter)

        injected_players.add(player_id)

    return bets_df, injected_players

def _inject_identity_fraud(transactions_df: pd.DataFrame, rings: list[list[str]]) -> pd.DataFrame:
    """
    Force an elevated CPF/bank-account mismatch rate on a fraudulent
    player's transactions -- modeling identity fraud (e.g. using a
    third party's bank account to bypass self-exclusion or launder
    funds).

    Each ring here has exactly one member (see _select_fraud_players),
    since this pattern acts alone rather than in coordinated groups.

    Returns a modified COPY of transactions_df.
    """
    transactions_df = transactions_df.copy()

    for ring in rings:
        player_id = ring[0]
        player_txn_idx = transactions_df.index[transactions_df["player_id"] == player_id]

        is_mismatch = cfg.rng.random(len(player_txn_idx)) < cfg.IDENTITY_FRAUD_CPF_MISMATCH_RATE
        transactions_df.loc[player_txn_idx, "bank_account_cpf_match"] = ~is_mismatch

    return transactions_df

def _resolve_advantaged_round(
    stake: float, target_rtp: float, win_rate: float, stake_boost_on_win: float
) -> tuple[float, float]:
    """
    Same win/loss mechanics as _resolve_round() (Phase 1), but with a
    boosted win FREQUENCY (see config.py Part 21 for why frequency,
    not payout magnitude). Additionally, on a WIN, stake itself is
    boosted before computing payout -- models bet-spread behavior:
    a real advantage player bets bigger specifically when they know
    the edge is active, not uniformly across all rounds. A LOSS
    leaves stake untouched -- the player wouldn't know to bet big on
    a round they were going to lose.

    Returns
    -------
    (stake used for this round, payout) -- stake is returned because
    it may differ from the input on a win.
    """
    is_win = cfg.rng.random() < win_rate
    if not is_win:
        return stake, 0.0
    boosted_stake = round(stake * stake_boost_on_win, 2)
    average_multiplier = target_rtp / win_rate
    multiplier = cfg.rng.exponential(scale=average_multiplier)
    payout = round(boosted_stake * multiplier, 2)
    return boosted_stake, payout

def _inject_live_casino_advantage(
    rounds_df: pd.DataFrame, rings: list[list[str]]
) -> tuple[pd.DataFrame, set[str]]:
    """
    For each (single-member) ring, overwrite a fraction of the
    player's own existing Live Casino rounds with a payout resolved
    at a boosted win FREQUENCY (LIVE_CASINO_WIN_RATE_BOOST above
    CASINO_WIN_RATE, targeting LIVE_CASINO_TARGET_RTP -- see config.py
    Part 21) -- the observable symptom of both real-world mechanisms
    this pattern covers (transmission-delay advantage play, or dealer
    collusion favoring one player): winning more often than the
    game's own mathematics should allow, and betting bigger
    specifically on those wins (bet-spread behavior). provider and
    played_at are left untouched, since this pattern is about
    outcome and stake-on-win, not timing (unlike
    professionalized_botting, which targets timing/stake entropy
    directly).

    A ring member with fewer than LIVE_CASINO_MIN_ROUNDS_TO_OVERWRITE
    own Live Casino rounds is silently skipped -- injected_players
    tracks who actually received the pattern, same "no ghost fraud"
    principle as _inject_hedge_betting()/_inject_professionalized_botting().

    Returns
    -------
    (modified COPY of rounds_df, set of player_ids actually injected)
    """
    rounds_df = rounds_df.copy()
    injected_players: set[str] = set()
    boosted_win_rate = cfg.CASINO_WIN_RATE + cfg.LIVE_CASINO_WIN_RATE_BOOST

    for ring in rings:
        player_id = ring[0]
        player_round_idx = rounds_df.index[
            (rounds_df["player_id"] == player_id) & (rounds_df["game_type"] == "Live Casino")
        ]
        if len(player_round_idx) < cfg.LIVE_CASINO_MIN_ROUNDS_TO_OVERWRITE:
            continue

        fraction = cfg.rng.uniform(*cfg.LIVE_CASINO_OVERWRITE_FRACTION_RANGE)
        n_to_overwrite = max(int(len(player_round_idx) * fraction), cfg.LIVE_CASINO_MIN_ROUNDS_TO_OVERWRITE)
        n_to_overwrite = min(n_to_overwrite, len(player_round_idx))
        chosen_idx = cfg.rng.choice(player_round_idx, size=n_to_overwrite, replace=False)

        for round_idx in chosen_idx:
            stake = rounds_df.loc[round_idx, "stake"]
            new_stake, payout = _resolve_advantaged_round(
                stake, cfg.LIVE_CASINO_TARGET_RTP, boosted_win_rate, cfg.LIVE_CASINO_STAKE_BOOST_ON_WIN
            )
            rounds_df.loc[round_idx, "stake"] = new_stake
            rounds_df.loc[round_idx, "payout"] = payout
            rounds_df.loc[round_idx, "ggr"] = round(new_stake - payout, 2)

        injected_players.add(player_id)

    return rounds_df, injected_players

# ---------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------
def inject_fraud(
    players_df: pd.DataFrame,
    sessions_df: pd.DataFrame,
    bets_df: pd.DataFrame,
    transactions_df: pd.DataFrame,
    events_df: pd.DataFrame,
    rounds_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Orchestrate fraud injection across all five base tables.

    Selects which players participate in which fraud pattern, applies
    each pattern's mutation to the relevant table, and labels every
    fraud participant in players_df (is_fraud, fraud_type) as ground
    truth for the detection layer to be evaluated against later.

    Returns
    -------
    Modified copies of (players_df, sessions_df, bets_df, transactions_df, rounds_df).
    """
    players_df = players_df.copy()
    rings_by_type = _select_fraud_players(players_df)

    sessions_df = _inject_linked_accounts(sessions_df, rings_by_type["linked_accounts"])
    bets_df, hedge_betting_injected = _inject_hedge_betting(bets_df, events_df, rings_by_type["hedge_betting"])
    bets_df, botting_injected = _inject_professionalized_botting(bets_df, rings_by_type["professionalized_botting"])
    transactions_df = _inject_identity_fraud(transactions_df, rings_by_type["identity_fraud"])
    rounds_df, live_casino_injected = _inject_live_casino_advantage(rounds_df, rings_by_type["live_casino_advantage"])

    for fraud_type, rings in rings_by_type.items():
        for ring in rings:
            ring_players = ring
            if fraud_type == "hedge_betting":
                 # Only label players whose forced bet actually landed --
                 # a ring member skipped for lack of bets never received
                 # the pattern, so labeling them fraud would be a false
                 # ground-truth entry with no real signal behind it.
                 ring_players = [pid for pid in ring if pid in hedge_betting_injected]
            elif fraud_type == "professionalized_botting":
                ring_players = [pid for pid in ring if pid in botting_injected]
            elif fraud_type == "live_casino_advantage":
                ring_players = [pid for pid in ring if pid in live_casino_injected]
            ring_mask = players_df["player_id"].isin(ring_players)
            players_df.loc[ring_mask, "is_fraud"] = True
            players_df.loc[ring_mask, "fraud_type"] = fraud_type

    identity_fraud_players = [pid for ring in rings_by_type["identity_fraud"] for pid in ring]
    players_df.loc[players_df["player_id"].isin(identity_fraud_players), "is_self_excluded"] = True

    return players_df, sessions_df, bets_df, transactions_df, rounds_df


if __name__ == "__main__":
    from generate_events import generate_events
    from generate_players import generate_players
    from generate_sessions import generate_sessions
    from generate_sportsbook_bets import generate_sportsbook_bets
    from generate_casino_rounds import generate_casino_rounds
    from generate_transactions import generate_transactions

    events_df = generate_events()
    players_df = generate_players()
    sessions_df = generate_sessions(players_df)
    bets_df = generate_sportsbook_bets(sessions_df, events_df)
    rounds_df = generate_casino_rounds(sessions_df)
    transactions_df = generate_transactions(players_df, bets_df, rounds_df)

    players_df, sessions_df, bets_df, transactions_df, rounds_df = inject_fraud(
        players_df, sessions_df, bets_df, transactions_df, events_df, rounds_df
    )

    print("Fraud players by type:\n", players_df[players_df["is_fraud"]]["fraud_type"].value_counts(), "\n")

    # linked_accounts: fraud players' sessions should show far fewer
    # unique devices than unique players (proof of sharing)
    linked_ids = players_df.loc[players_df["fraud_type"] == "linked_accounts", "player_id"]
    linked_sessions = sessions_df[sessions_df["player_id"].isin(linked_ids)]
    print(
        "Linked accounts -- unique players:", linked_ids.nunique(),
        "| unique devices used:", linked_sessions["device_id"].nunique(), "\n"
    )

    # hedge_betting: every fraud player should have at least one forced
    # multiple+cashout bet (the exact pattern we injected)
    hedge_ids = players_df.loc[players_df["fraud_type"] == "hedge_betting", "player_id"]
    hedge_bets = bets_df[bets_df["player_id"].isin(hedge_ids)]
    forced_pattern = hedge_bets[(hedge_bets["bet_type"] == "multiple") & (hedge_bets["status"] == "cashout")]
    print(
        "Hedge betting -- players with the injected multiple+cashout pattern:",
        forced_pattern["player_id"].nunique(), "out of", hedge_ids.nunique(), "\n"
    )
    botting_ids = players_df.loc[players_df["fraud_type"] == "professionalized_botting", "player_id"]
    injected_botting_bets = bets_df[
        bets_df["player_id"].isin(botting_ids)
        & bets_df["stake"].isin(cfg.BOTTING_STAKE_VALUES)
    ]
        
    print(
        "Professionalized botting -- players with pattern:", botting_ids.nunique(),
        "| avg distinct stake values per player:", injected_botting_bets.groupby("player_id")["stake"].nunique().mean(),
        "| avg win rate:", (injected_botting_bets["status"] == "won").mean(), "\n"
    )
    genuine_rings = forced_pattern.groupby(["event_id", "stake"])["player_id"].nunique()
    genuine_rings = genuine_rings[genuine_rings >= 2]
    print("Hedge betting -- genuine rings (shared event_id + shared stake):\n", genuine_rings, "\n")
    print("Total players in genuine rings:", genuine_rings.sum(), "out of", hedge_ids.nunique())


    # identity_fraud: CPF mismatch and self-exclusion should both be elevated
    identity_ids = players_df.loc[players_df["fraud_type"] == "identity_fraud", "player_id"]
    identity_txns = transactions_df[transactions_df["player_id"].isin(identity_ids)]
    print("Identity fraud -- CPF mismatch rate:", (~identity_txns["bank_account_cpf_match"]).mean(), "(target: 0.80)")
    print(
        "Identity fraud -- self-excluded rate:",
        players_df.loc[players_df["player_id"].isin(identity_ids), "is_self_excluded"].mean(),
        "(should be 1.0)"
    )

    # live_casino_advantage: injected rounds' RTP should sit well above
    # the population's configured Live Casino RTP
    live_casino_ids = players_df.loc[players_df["fraud_type"] == "live_casino_advantage", "player_id"]
    live_casino_rounds = rounds_df[
        rounds_df["player_id"].isin(live_casino_ids) & (rounds_df["game_type"] == "Live Casino")
    ]
    print(
        "Live casino advantage -- RTP of injected rounds:",
        live_casino_rounds["payout"].sum() / live_casino_rounds["stake"].sum(),
        "| population Live Casino RTP:", cfg.RTP_BY_GAME_TYPE["Live Casino"]
    )