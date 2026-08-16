-- inject_fraud.py's _inject_linked_accounts forces EVERY session of
-- EVERY ring member onto one shared device_id -- so a linked_accounts
-- player should show exactly 1 distinct_devices, never more or fewer.
-- Passes (0 rows) only if that holds for every linked_accounts player.

select player_id
from {{ ref('player_features') }}
where fraud_type = 'linked_accounts'
  and distinct_devices != 1
