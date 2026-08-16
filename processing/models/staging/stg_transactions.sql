-- column list explicit for schema-drift safety from the raw
-- transactions source.
select
    transaction_id,
    player_id,
    transaction_type,
    amount,
    payment_method,
    status,
    bank_account_cpf_match,
    created_at
from {{ source('raw', 'transactions') }}
