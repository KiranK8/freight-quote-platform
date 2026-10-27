{{ config(alias='customer_contract') }}

-- Customer contracts as phase 7 uses them: validity [valid_from, valid_to), the price
-- list (tariff_ref), discount, diesel and toll terms. Only OK and WARN contracts; the
-- evidence (matching sentences) stays with each contract.

select
    contract_id::text                     as contract_id,
    customer_no::text                     as customer_no,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    price_basis::text                     as price_basis,
    tariff_ref::text                      as tariff_ref,
    discount_pct::numeric(6, 2)           as discount_pct,
    diesel_mode::text                     as diesel_mode,
    diesel_fixed_pct::numeric(6, 2)       as diesel_fixed_pct,
    toll_mode::text                       as toll_mode,
    toll_value::numeric(10, 4)            as toll_value,
    payment_terms_days::integer           as payment_terms_days,
    min_confidence::numeric(3, 2)         as min_confidence,
    evidence::jsonb                       as evidence,
    dq_status::text                       as dq_status,
    dq_reasons::text[]                    as dq_reasons,
    source_file::text                     as source_file
from {{ ref('contract') }}
where dq_status <> 'ERROR'
