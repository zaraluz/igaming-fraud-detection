-- column list explicit for schema-drift safety from the raw
-- sportsbook_bets source.
select
    bet_id,
    session_id,
    player_id,
    event_id,
    sport,
    bet_type,
    market,
    odds,
    stake,
    payout,
    ggr,
    status,
    is_live,
    placed_at
from {{ source('raw', 'sportsbook_bets') }}
