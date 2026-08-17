-- Final mart: one row per player, LEFT JOIN of stg_players against
-- all 6 feature groups. Numeric metrics are COALESCEd to 0 for
-- players with no activity in that area (e.g. a player with zero
-- bets gets every features_betting metric as 0, not null) -- a
-- detection model downstream can't work with null features.
-- is_fraud/fraud_type are ground truth only, never a feature input.

with players as (
    select player_id
    from {{ ref('stg_players') }}
)

select
    players.player_id,

    -- features_activity
    coalesce(features_activity.total_sessions, 0) as total_sessions,
    coalesce(features_activity.total_bets, 0) as total_bets,
    coalesce(features_activity.total_rounds, 0) as total_rounds,
    coalesce(features_activity.active_days, 0) as active_days,
    coalesce(features_activity.avg_session_duration_minutes, 0) as avg_session_duration_minutes,
    coalesce(features_activity.avg_bets_per_session, 0) as avg_bets_per_session,
    coalesce(features_activity.avg_rounds_per_session, 0) as avg_rounds_per_session,

    -- features_financial
    coalesce(features_financial.total_deposited, 0) as total_deposited,
    coalesce(features_financial.total_withdrawn, 0) as total_withdrawn,
    coalesce(features_financial.total_staked_sportsbook, 0) as total_staked_sportsbook,
    coalesce(features_financial.total_staked_casino, 0) as total_staked_casino,
    coalesce(features_financial.total_ggr_sportsbook, 0) as total_ggr_sportsbook,
    coalesce(features_financial.total_ggr_casino, 0) as total_ggr_casino,
    coalesce(features_financial.total_ggr, 0) as total_ggr,
    coalesce(features_financial.deposit_to_withdrawal_ratio, 0) as deposit_to_withdrawal_ratio,
    coalesce(features_financial.hours_first_deposit_to_first_bet, 0) as hours_first_deposit_to_first_bet,
    coalesce(features_financial.hours_first_deposit_to_first_withdrawal, 0)
        as hours_first_deposit_to_first_withdrawal,

    -- features_device
    coalesce(features_device.distinct_devices, 0) as distinct_devices,
    coalesce(features_device.distinct_ips, 0) as distinct_ips,
    coalesce(features_device.device_reuse_rate, 0) as device_reuse_rate,
    coalesce(features_device.ip_reuse_rate, 0) as ip_reuse_rate,

    -- features_betting
    coalesce(features_betting.pct_multiple_bets, 0) as pct_multiple_bets,
    coalesce(features_betting.cashout_rate, 0) as cashout_rate,
    coalesce(features_betting.void_rate, 0) as void_rate,
    coalesce(features_betting.avg_odds, 0) as avg_odds,
    coalesce(features_betting.pct_high_odds_bets, 0) as pct_high_odds_bets,
    coalesce(features_betting.actual_win_rate, 0) as actual_win_rate,
    coalesce(features_betting.avg_implied_probability, 0) as avg_implied_probability,

    -- features_casino
    coalesce(features_casino.distinct_game_types, 0) as distinct_game_types,
    coalesce(features_casino.distinct_providers, 0) as distinct_providers,
    coalesce(features_casino.total_casino_stake, 0) as total_casino_stake,
    coalesce(features_casino.casino_rtp_observed, 0) as casino_rtp_observed,
    coalesce(features_casino.total_live_casino_rounds, 0) as total_live_casino_rounds,
    coalesce(features_casino.live_casino_rtp_observed, 0) as live_casino_rtp_observed,
    coalesce(features_casino.live_casino_win_rate, 0) as live_casino_win_rate,
    coalesce(features_casino.live_casino_stake_win_loss_ratio, 1.0) as live_casino_stake_win_loss_ratio,

    -- features_compliance (is_self_excluded/kyc_status are passthrough
    -- attributes, always present -- no coalesce needed)
    coalesce(features_compliance.cpf_mismatch_rate, 0) as cpf_mismatch_rate,
    features_compliance.is_self_excluded,
    features_compliance.kyc_status,

    -- Ground truth -- never used as a feature input, only for
    -- labeling/evaluating the detection layer later (Phase 3+).
    stg_players.is_fraud,
    stg_players.fraud_type

from players
left join {{ ref('stg_players') }} as stg_players
    on players.player_id = stg_players.player_id
left join {{ ref('features_activity') }} as features_activity
    on players.player_id = features_activity.player_id
left join {{ ref('features_financial') }} as features_financial
    on players.player_id = features_financial.player_id
left join {{ ref('features_device') }} as features_device
    on players.player_id = features_device.player_id
left join {{ ref('features_betting') }} as features_betting
    on players.player_id = features_betting.player_id
left join {{ ref('features_casino') }} as features_casino
    on players.player_id = features_casino.player_id
left join {{ ref('features_compliance') }} as features_compliance
    on players.player_id = features_compliance.player_id
