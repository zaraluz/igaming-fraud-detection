-- Grain: player_id. Inner join is safe here (not left) -- every
-- player always has a registration_device_id and at least one
-- session, so no player is ever dropped by this join.

select
    stg_sessions.player_id,
    count(distinct stg_sessions.device_id) as distinct_devices,
    count(distinct stg_sessions.ip_address) as distinct_ips,
    avg(case when stg_sessions.device_id = stg_players.registration_device_id then 1.0 else 0.0 end)
        as device_reuse_rate,
    avg(case when stg_sessions.ip_address = stg_players.registration_ip then 1.0 else 0.0 end)
        as ip_reuse_rate
from {{ ref('stg_sessions') }} as stg_sessions
inner join {{ ref('stg_players') }} as stg_players
    on stg_sessions.player_id = stg_players.player_id
group by stg_sessions.player_id
