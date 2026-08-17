-- inject_fraud.py's _inject_live_casino_advantage boosts win FREQUENCY
-- (not just payout magnitude) on overwritten rounds -- so the
-- live_casino_advantage group's average live_casino_win_rate should be
-- clearly higher than the legitimate population's. win_rate is a
-- Bernoulli proportion (low variance at realistic round counts),
-- unlike the RTP ratio which is dominated by the exponential
-- payout-size distribution and proved statistically unstable (see
-- Notion Log de decisões). Fails (returns 1 row) if the fraud group
-- isn't higher.

with fraud_group as (
    select avg(live_casino_win_rate) as avg_win_rate
    from {{ ref('player_features') }}
    where fraud_type = 'live_casino_advantage'
),

legitimate_group as (
    select avg(live_casino_win_rate) as avg_win_rate
    from {{ ref('player_features') }}
    where is_fraud = false
)

select
    fraud_group.avg_win_rate as live_casino_fraud_avg_win_rate,
    legitimate_group.avg_win_rate as legitimate_avg_win_rate
from fraud_group
cross join legitimate_group
where fraud_group.avg_win_rate <= legitimate_group.avg_win_rate
