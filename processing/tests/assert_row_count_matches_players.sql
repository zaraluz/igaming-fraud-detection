-- player_features.sql's grain is "one row per player" -- row counts
-- against stg_players should match exactly (catches both a dropped
-- player and an accidental fan-out from one of the 6 feature-group
-- joins). Passes (0 rows) only if the two counts are equal.

with player_features_count as (
    select count(*) as row_count
    from {{ ref('player_features') }}
),

stg_players_count as (
    select count(*) as row_count
    from {{ ref('stg_players') }}
)

select
    player_features_count.row_count as player_features_row_count,
    stg_players_count.row_count as stg_players_row_count
from player_features_count
cross join stg_players_count
where player_features_count.row_count != stg_players_count.row_count
