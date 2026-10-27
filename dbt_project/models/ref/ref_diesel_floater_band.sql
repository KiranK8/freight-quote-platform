{{ config(alias='diesel_floater_band') }}

-- Diesel floater: diesel price band [price_from, price_to) -> surcharge percent.

select
    price_from::numeric(6, 3)             as price_from,
    price_to::numeric(6, 3)               as price_to,
    surcharge_pct::numeric(6, 2)          as surcharge_pct,
    source_file::text                     as source_file
from {{ ref('diesel_floater_band') }}
where dq_status <> 'ERROR'
