{{ config(alias='ftl_rate') }}

-- Full truck load rates: EUR per road km by vehicle and distance band (km_from, km_to],
-- at least min_price.

select
    vehicle::text                         as vehicle,
    km_from::integer                      as km_from,
    km_to::integer                        as km_to,
    price_per_km::numeric(10, 4)          as price_per_km,
    min_price::numeric(12, 2)             as min_price,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    source_file::text                     as source_file,
    sheet::text                           as sheet,
    source_ref::text                      as cell_ref
from {{ ref('ftl_rate') }}
where dq_status <> 'ERROR'
