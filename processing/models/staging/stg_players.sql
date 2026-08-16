-- column list explicit for schema-drift safety from the raw players
-- source. No business transformation here -- just a stable boundary
-- between the external Parquet file and the marts layer.
select
    player_id,
    username,
    country,
    currency,
    registration_device_id,
    registration_ip,
    is_test_account,
    account_created_at,
    kyc_status,
    is_self_excluded,
    is_fraud,
    fraud_type
from {{ source('raw', 'players') }}
