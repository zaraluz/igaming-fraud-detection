-- column list explicit for schema-drift safety from the raw sessions
-- source.
select
    session_id,
    player_id,
    device_id,
    ip_address,
    session_start,
    session_end
from {{ source('raw', 'sessions') }}
