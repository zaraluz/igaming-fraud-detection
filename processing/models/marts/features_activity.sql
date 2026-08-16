    -- Grain: player_id. Base is sessions_agg, not stg_players -- every
    -- player generated in Phase 1 always has at least one session
    -- (SESSIONS_PER_PLAYER_RANGE), so this already covers the full
    -- population in practice. bets_agg/rounds_agg are coalesced to 0
    -- inline since they're needed for the per-session ratios below, not
    -- deferred to the final join like the other feature marts.

    with sessions_agg as (
        select
            player_id,
            count(*) as total_sessions,
            avg({{ dbt.datediff('session_start', 'session_end', 'minute') }}) as avg_session_duration_minutes
        from {{ ref('stg_sessions') }}
        group by player_id
    ),

    bets_agg as (
        select player_id, count(*) as total_bets
        from {{ ref('stg_sportsbook_bets') }}
        group by player_id
    ),

    rounds_agg as (
        select player_id, count(*) as total_rounds
        from {{ ref('stg_casino_rounds') }}
        group by player_id
    ),

    -- Every distinct calendar date the player touched the platform in any
    -- way. A session with zero bets/rounds still counts as an active day;
    -- union + distinct means a bet/round on the same day as its parent
    -- session is never double-counted.
    active_dates as (
        select player_id, cast(session_start as date) as activity_date
        from {{ ref('stg_sessions') }}

        union

        select player_id, cast(placed_at as date) as activity_date
        from {{ ref('stg_sportsbook_bets') }}

        union

        select player_id, cast(played_at as date) as activity_date
        from {{ ref('stg_casino_rounds') }}
    ),

    active_days_agg as (
        select player_id, count(distinct activity_date) as active_days
        from active_dates
        group by player_id
    )

    select
        sessions_agg.player_id,
        sessions_agg.total_sessions,
        coalesce(bets_agg.total_bets, 0) as total_bets,
        coalesce(rounds_agg.total_rounds, 0) as total_rounds,
        coalesce(active_days_agg.active_days, 0) as active_days,
        sessions_agg.avg_session_duration_minutes,
        coalesce(bets_agg.total_bets, 0) / nullif(sessions_agg.total_sessions, 0) as avg_bets_per_session,
        coalesce(rounds_agg.total_rounds, 0) / nullif(sessions_agg.total_sessions, 0) as avg_rounds_per_session
    from sessions_agg
    left join bets_agg on sessions_agg.player_id = bets_agg.player_id
    left join rounds_agg on sessions_agg.player_id = rounds_agg.player_id
    left join active_days_agg on sessions_agg.player_id = active_days_agg.player_id
