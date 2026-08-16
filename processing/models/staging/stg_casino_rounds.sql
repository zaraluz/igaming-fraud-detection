-- column list explicit for schema-drift safety from the raw
-- casino_rounds source.
select
    round_id,
    session_id,
    player_id,
    provider,
    game_type,
    stake,
    payout,
    ggr,
    played_at
from {{ source('raw', 'casino_rounds') }}
