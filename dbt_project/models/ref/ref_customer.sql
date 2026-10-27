{{ config(alias='customer') }}

-- Customer master with history (SCD2, from the snapshot customer_snapshot): one row per
-- customer and version; is_current marks today's data. Only rows without errors.

select
    customer_no::text                     as customer_no,
    name::text                            as name,
    legal_form::text                      as legal_form,
    street::text                          as street,
    plz::text                             as plz,
    city::text                            as city,
    customer_group::text                  as customer_group,
    payment_terms_days::integer           as payment_terms_days,
    credit_limit::numeric(12, 2)          as credit_limit,
    status::text                          as status,
    in_erp_file::boolean                  as in_erp_file,
    in_legacy_file::boolean               as in_legacy_file,
    dbt_valid_from::timestamptz           as valid_from,
    dbt_valid_to::timestamptz             as valid_to,
    (dbt_valid_to is null)::boolean       as is_current,
    source_file::text                     as source_file
from {{ ref('customer_snapshot') }}
