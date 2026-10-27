{{ config(alias='tariff') }}

-- Price list versions: one row per price list and validity period (OK and WARN only).

select
    tariff_id::text                       as tariff_id,
    tariff_ref::text                      as tariff_ref,
    owner::text                           as owner,
    owner_ref::text                       as owner_ref,
    name::text                            as name,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    minimum_charge::numeric(12, 2)        as minimum_charge,
    dq_status::text                       as dq_status,
    dq_reasons::text[]                    as dq_reasons,
    source_file::text                     as source_file,
    sheet::text                           as sheet
from {{ ref('tariff') }}
where dq_status <> 'ERROR'
