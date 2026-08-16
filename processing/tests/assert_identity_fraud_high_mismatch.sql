-- inject_fraud.py's _inject_identity_fraud forces an 80% CPF/bank
-- mismatch rate (IDENTITY_FRAUD_CPF_MISMATCH_RATE) on every
-- identity_fraud player's transactions, vs. ~1.5% in the normal
-- population -- well above chance of falling below 50% even with
-- injection randomness. Passes (0 rows) if every identity_fraud
-- player clears that bar.

select player_id
from {{ ref('player_features') }}
where fraud_type = 'identity_fraud'
  and cpf_mismatch_rate < 0.5
