-- inject_fraud.py's _inject_live_casino_advantage boosts stake
-- specifically on rounds that resolve as wins (bet-spread behavior)
-- -- so the live_casino_advantage group's average
-- live_casino_stake_win_loss_ratio should be clearly higher than the
-- legitimate population's. Fails (returns 1 row) if the fraud group
-- isn't higher.

with fraud_group as (
    select avg(live_casino_stake_win_loss_ratio) as avg_ratio
    from {{ ref('player_features') }}
    where fraud_type = 'live_casino_advantage'
),

legitimate_group as (
    select avg(live_casino_stake_win_loss_ratio) as avg_ratio
    from {{ ref('player_features') }}
    where is_fraud = false
)

select
    fraud_group.avg_ratio as live_casino_fraud_avg_ratio,
    legitimate_group.avg_ratio as legitimate_avg_ratio
from fraud_group
cross join legitimate_group
where fraud_group.avg_ratio <= legitimate_group.avg_ratio
