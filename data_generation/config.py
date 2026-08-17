"""
config.py

Central configuration and reference/categorical values for the
Synthetic iGaming Fraud Detection Pipeline.

IMPORTANT: the categorical values below were reverse-engineered from
the *structure* of real BetConstruct-powered sportsbook/casino exports
(column names and business vocabulary only). No real customer data
(names, emails, IPs, financial history) is used anywhere in this
project. Every record produced by this pipeline is 100% synthetic,
generated with Faker + numpy's random generator.
"""

import numpy as np
from faker import Faker

# ---------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------
RANDOM_SEED = 42
rng = np.random.default_rng(RANDOM_SEED)
Faker.seed(RANDOM_SEED)


# ---------------------------------------------------------------------
# Population size and behavioral fraud rate
# ---------------------------------------------------------------------
N_PLAYERS = 1500
FRAUD_RATE = 0.04

# ---------------------------------------------------------------------
# Geography and currency
# ---------------------------------------------------------------------
COUNTRIES = ["BR", "PT", "AR", "CO", "MX", "PE", "CL"]
COUNTRY_WEIGHTS = [0.72, 0.08, 0.06, 0.05, 0.04, 0.03, 0.02]

CURRENCY = "BRL"

# ---------------------------------------------------------------------
# Channels / devices
# ---------------------------------------------------------------------
DEVICE_SOURCES = ["mobile", "web"]
DEVICE_SOURCE_WEIGHTS = [0.78, 0.22]

# ---------------------------------------------------------------------
# Sportsbook categories
# ---------------------------------------------------------------------
SPORTS = ["Football", "Basketball", "Ice Hockey", "Tennis", "Volleyball", "MMA", "eSports"]
BET_TYPES = ["single", "multiple"]
BET_STATUS = ["won", "lost", "cashout", "void"]

# ---------------------------------------------------------------------
# Casino categories
# ---------------------------------------------------------------------
CASINO_PROVIDERS = [
    "Pragmatic Play", "Evolution Gaming", "Habanero", "KAGaming",
    "Fazi", "GameArt", "PG Soft", "Playtech", "Spribe",
]
CASINO_GAME_TYPES = ["Slots", "Live Casino", "Crash", "Table Games"]

# ---------------------------------------------------------------------
# Transactions and bonuses
# ---------------------------------------------------------------------
TRANSACTION_TYPES = ["deposit", "withdrawal"]
PAYMENT_METHODS = ["PIX", "debit_card", "bank_transfer"]
PAYMENT_METHOD_WEIGHTS = [0.80, 0.12, 0.08]
TRANSACTION_STATUS = ["confirmed", "pending", "rejected", "cancelled"]

BONUS_TYPES = ["none", "freebet", "deposit_bonus", "cashback"]
BONUS_TYPE_WEIGHTS = [0.80, 0.08, 0.09, 0.03]

# ---------------------------------------------------------------------
# Regulatory compliance (Brazil)
# ---------------------------------------------------------------------
CPF_MATCH_RATE = 0.985       # % of transactions where the bank account matches the player's CPF
SELF_EXCLUSION_RATE = 0.02   # % of players who self-excluded at some point

KYC_STATUSES = ["verified", "pending", "failed"]
KYC_STATUS_WEIGHTS = [0.95, 0.03, 0.02]

# ---------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------
SESSIONS_PER_PLAYER_RANGE = (5, 50)
DEVICE_REUSE_RATE = 0.90
SESSION_DURATION_MINUTES_RANGE = (2, 180)

# ---------------------------------------------------------------------
# Sportsbook bets: odds, stake, and status
# ---------------------------------------------------------------------
ODDS_RANGE_SINGLE = (1.10, 5.00)
ODDS_RANGE_MULTIPLE = (2.00, 50.00)
BET_TYPE_WEIGHTS = [0.65, 0.35]  # single, multiple

STAKE_RANGE = (5, 500)  # BRL

VOID_RATE = 0.02      # % of bets cancelled (postponed event, odds error, etc.)
CASHOUT_RATE = 0.06   # % of bets closed early by the player

IS_LIVE_RATE = 0.15

# ---------------------------------------------------------------------
# House margin: granular by sport + market
# ---------------------------------------------------------------------
HOUSE_MARGIN_BY_SPORT = {
    "Football": 0.05,      # most popular/liquid market in Brazil -- lowest margin
    "Basketball": 0.06,
    "Tennis": 0.06,
    "Ice Hockey": 0.07,
    "Volleyball": 0.07,
    "MMA": 0.08,
    "eSports": 0.08,        # least liquid -- highest margin
}

MARKETS = ["Match Winner", "Handicap", "Over/Under", "Both Teams to Score", "Correct Score"]
MARKET_WEIGHTS = [0.45, 0.20, 0.20, 0.10, 0.05]

MARKET_MARGIN_ADJUSTMENT = {
    "Match Winner": 0.000,          # simplest market -- no extra margin
    "Handicap": 0.005,
    "Over/Under": 0.010,
    "Both Teams to Score": 0.015,
    "Correct Score": 0.040,          # hardest to price -- big extra margin
}

# ---------------------------------------------------------------------
# Bets per session
# ---------------------------------------------------------------------
BETS_PER_SESSION_RANGE = (0, 6)

# ---------------------------------------------------------------------
# Casino rounds: RTP, stake, and volume
# ---------------------------------------------------------------------
CASINO_WIN_RATE = 0.25     # % of rounds that pay out anything above zero

CASINO_STAKE_RANGE = (2, 200)  # BRL -- casino stakes tend to be smaller and more frequent
ROUNDS_PER_SESSION_RANGE = (0, 30)  # casino rounds are much more frequent than sportsbook bets

# ---------------------------------------------------------------------
# Transactions per player
# ---------------------------------------------------------------------
TRANSACTIONS_PER_PLAYER_RANGE = (3, 40)
DEPOSIT_VS_WITHDRAWAL_WEIGHTS = [0.65, 0.35]  # deposit, withdrawal

DEPOSIT_AMOUNT_RANGE = (10, 1000)    # BRL
WITHDRAWAL_AMOUNT_RANGE = (20, 800)  # BRL
TRANSACTION_STATUS_WEIGHTS = [0.90, 0.05, 0.03, 0.02]  # confirmed, pending, rejected, cancelled

# ---------------------------------------------------------------------
# Fraud injection
# ---------------------------------------------------------------------
FRAUD_TYPES = ["linked_accounts", "hedge_betting", "identity_fraud", "professionalized_botting", "live_casino_advantage"]
FRAUD_TYPE_WEIGHTS = [0.35, 0.22, 0.18, 0.13, 0.12]

FRAUD_RING_SIZE_RANGE = (2, 5)  # players per ring (linked_accounts and hedge_betting)

IDENTITY_FRAUD_CPF_MISMATCH_RATE = 0.80  # vs. ~1.5% in the normal population

# ---------------------------------------------------------------------
# Stake distribution (log-normal, not uniform)
# ---------------------------------------------------------------------
STAKE_LOGNORMAL_MEDIAN = 40      # BRL -- sportsbook: most bettors stake small amounts
STAKE_LOGNORMAL_SIGMA = 0.9      # spread; higher = fatter tail toward big stakes

CASINO_STAKE_LOGNORMAL_MEDIAN = 15   # BRL -- casino stakes are smaller and more frequent
CASINO_STAKE_LOGNORMAL_SIGMA = 0.8

# ---------------------------------------------------------------
# Granular RTP (by game type)
# ---------------------------------------------------------------
RTP_BY_GAME_TYPE = {
    "Slots": 0.96,         # industry standard, 94-97% -- keeps the old flat CASINO_RTP value
    "Live Casino": 0.975,  # live-dealer table games, closer to the true mathematical odds
    "Crash": 0.97,         # Aviator-style games, RTP is usually disclosed transparently, 96-98%
    "Table Games": 0.985,  # RNG blackjack/roulette/baccarat, very low mathematical house edge
}

# ---------------------------------------------------------------------
# Sporting events
# ---------------------------------------------------------------------
N_EVENTS = 2000
EVENT_DAYS_BACK = 365


# ---------------------------------------------------------------
# Professionalized botting
# ---------------------------------------------------------------
BOTTING_BET_INTERVAL_SECONDS = 30       # near-fixed gap between bets -- mechanical regularity, low timing entropy
BOTTING_INTERVAL_JITTER_SECONDS = 2     # tiny random jitter so gaps aren't bit-for-bit identical, still very low entropy
BOTTING_STAKE_VALUES = [10.0, 15.0, 20.0]  # small fixed set the bot cycles through -- low stake entropy vs. the natural log-normal spread
BOTTING_WIN_RATE_BOOST = 0.25           # extra win probability on top of the fair (1-margin) baseline -- the exploited edge
BOTTING_OVERWRITE_FRACTION_RANGE = (0.40, 0.70)  # fraction of the player's OWN bets overwritten -- scales with their history, instead of a fixed count that dilutes differently per player
BOTTING_MIN_BETS_TO_OVERWRITE = 10      # floor so a player with very little history still gets a meaningful mechanical run

# ---------------------------------------------------------------
# Part 21 -- Live Casino advantage play
# Boosts WIN FREQUENCY, not just payout size, for the fraud mechanism.
# Boosting only payout size (first design) inherited the same
# zero-inflated heavy-tailed variance as organic play -- a player's
# live_casino_rtp_observed has high variance with only ~25 winning
# rounds to average over regardless of how big those wins are. More
# frequent, moderately-sized wins converge to a stable ratio much
# faster (law of large numbers) than rare, huge ones. This is also
# a more faithful model of the real mechanism: a player exploiting
# transmission delay or dealer collusion wins MORE OFTEN, not just
# bigger amounts occasionally.
# ---------------------------------------------------------------
LIVE_CASINO_WIN_RATE_BOOST = 0.25  # baseline CASINO_WIN_RATE=0.25 -> boosted 0.50
LIVE_CASINO_TARGET_RTP = 1.15  # target average payout ratio for overwritten rounds
LIVE_CASINO_OVERWRITE_FRACTION_RANGE = (0.40, 0.70)  # unchanged, still a fraction of own history
LIVE_CASINO_MIN_ROUNDS_TO_OVERWRITE = 10  # unchanged
LIVE_CASINO_STAKE_BOOST_ON_WIN = 1.6  # stake multiplier applied ONLY to rounds that resolve as wins within the overwritten subset -- models bet-spread behavior (betting bigger specifically when the advantage is active)