-- column list explicit for schema-drift safety from the raw events
-- source.
select
    event_id,
    sport,
    event_datetime
from {{ source('raw', 'events') }}
