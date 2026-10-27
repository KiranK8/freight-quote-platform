{{ config(alias='part_load_rate') }}

-- Part load rates: EUR per loading metre by distance band (km_from, km_to].

select
    km_from::integer                      as km_from,
    km_to::integer                        as km_to,
    price_per_ldm::numeric(10, 4)         as price_per_ldm,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    source_file::text                     as source_file,
    sheet::text                           as sheet,
    source_ref::text                      as cell_ref
from {{ ref('part_load_rate') }}
where dq_status <> 'ERROR'
