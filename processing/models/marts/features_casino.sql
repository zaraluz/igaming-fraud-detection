-- Grain: player_id, one row per player with at least one casino
-- round -- a player with zero rounds has no row here, coalesced to 0
-- downstream in player_features.sql.

select
    player_id,
    count(distinct game_type) as distinct_game_types,
    count(distinct provider) as distinct_providers,
    sum(stake) as total_casino_stake,

    -- Player-level RTP, NOT weighted by the player's own game_type
    -- mix -- a player who only plays high-RTP Table Games will look
    -- "hotter" here than one who plays low-RTP Slots at the same
    -- actual luck level. Weighting by game_type mix is a Phase 3
    -- refinement if it turns out to matter (see Notion Log de
    -- decisões).
    sum(payout) / nullif(sum(stake), 0) as casino_rtp_observed

from {{ ref('stg_casino_rounds') }}
group by player_id
