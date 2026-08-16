-- inject_fraud.py's _inject_hedge_betting forces every ring member's
-- injected bet to status = 'cashout' -- so the hedge_betting group's
-- average cashout_rate should be clearly higher than the legitimate
-- population's. Fails (returns 1 row) if the fraud group isn't higher.

with hedge_group as (
    select avg(cashout_rate) as avg_cashout_rate
    from {{ ref('player_features') }}
    where fraud_type = 'hedge_betting'
),

legitimate_group as (
    select avg(cashout_rate) as avg_cashout_rate
    from {{ ref('player_features') }}
    where is_fraud = false
)

select
    hedge_group.avg_cashout_rate as hedge_betting_avg_cashout_rate,
    legitimate_group.avg_cashout_rate as legitimate_avg_cashout_rate
from hedge_group
cross join legitimate_group
where hedge_group.avg_cashout_rate <= legitimate_group.avg_cashout_rate
