-- Grain: player_id. Base is transactions_agg -- every player has at
-- least a handful of deposit/withdrawal transactions (Phase 1,
-- TRANSACTIONS_PER_PLAYER_RANGE), so total_deposited/total_withdrawn
-- are always populated. bets_agg/rounds_agg are only present for
-- players who actually placed a bet/round -- player_features.sql
-- coalesces the gap to 0 for the rare player with none.

with transactions_agg as (
    select
        player_id,
        sum(case when transaction_type = 'deposit' then amount else 0 end) as total_deposited,
        sum(case when transaction_type = 'withdrawal' then amount else 0 end) as total_withdrawn,
        min(case when transaction_type = 'deposit' then created_at end) as first_deposit_at,
        min(case when transaction_type = 'withdrawal' then created_at end) as first_withdrawal_at
    from {{ ref('stg_transactions') }}
    group by player_id
),

bets_agg as (
    select
        player_id,
        sum(stake) as total_staked_sportsbook,
        sum(ggr) as total_ggr_sportsbook,
        min(placed_at) as first_bet_at
    from {{ ref('stg_sportsbook_bets') }}
    group by player_id
),

rounds_agg as (
    select
        player_id,
        sum(stake) as total_staked_casino,
        sum(ggr) as total_ggr_casino,
        min(played_at) as first_round_at
    from {{ ref('stg_casino_rounds') }}
    group by player_id
)

select
    transactions_agg.player_id,
    transactions_agg.total_deposited,
    transactions_agg.total_withdrawn,
    coalesce(bets_agg.total_staked_sportsbook, 0) as total_staked_sportsbook,
    coalesce(rounds_agg.total_staked_casino, 0) as total_staked_casino,
    coalesce(bets_agg.total_ggr_sportsbook, 0) as total_ggr_sportsbook,
    coalesce(rounds_agg.total_ggr_casino, 0) as total_ggr_casino,
    coalesce(bets_agg.total_ggr_sportsbook, 0) + coalesce(rounds_agg.total_ggr_casino, 0) as total_ggr,
    transactions_agg.total_deposited / nullif(transactions_agg.total_withdrawn, 0) as deposit_to_withdrawal_ratio,

    -- Simplified proxy, not a true deposit-to-bet match: the gap
    -- between the player's very first deposit and the earlier of
    -- their first sportsbook bet or first casino round. Matching a
    -- specific deposit to the specific bet/round it funded isn't
    -- possible from this data without inventing a link that doesn't
    -- exist -- same "reconciliation, not perfection" philosophy as
    -- the wallet balance logic in generate_transactions.py (Phase 1).
    -- The double coalesce (rather than a bare least()) makes the
    -- "earlier of the two" hold even when a player has only bets or
    -- only rounds, without depending on how the SQL engine's least()
    -- treats a NULL argument.
    {{ dbt.datediff(
        'transactions_agg.first_deposit_at',
        "least(coalesce(bets_agg.first_bet_at, rounds_agg.first_round_at), coalesce(rounds_agg.first_round_at, bets_agg.first_bet_at))",
        'hour'
    ) }} as hours_first_deposit_to_first_bet,

    {{ dbt.datediff('transactions_agg.first_deposit_at', 'transactions_agg.first_withdrawal_at', 'hour') }}
        as hours_first_deposit_to_first_withdrawal
from transactions_agg
left join bets_agg on transactions_agg.player_id = bets_agg.player_id
left join rounds_agg on transactions_agg.player_id = rounds_agg.player_id
