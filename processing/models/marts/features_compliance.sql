-- Grain: player_id. Base is stg_players, not stg_transactions --
-- is_self_excluded/kyc_status are player-level attributes that exist
-- for every player regardless of transaction history, so this must
-- cover the full population, unlike the other feature marts.

with transactions_agg as (
    select
        player_id,
        avg(case when not bank_account_cpf_match then 1.0 else 0.0 end) as cpf_mismatch_rate
    from {{ ref('stg_transactions') }}
    group by player_id
)

select
    stg_players.player_id,
    transactions_agg.cpf_mismatch_rate,
    stg_players.is_self_excluded,
    stg_players.kyc_status
from {{ ref('stg_players') }} as stg_players
left join transactions_agg on stg_players.player_id = transactions_agg.player_id
