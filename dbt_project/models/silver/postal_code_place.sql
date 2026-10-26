-- One typed row per GeoNames row (a place or district within a postcode), taken from
-- the latest load only. Every bronze load is complete and committed as a whole, so the
-- load with the newest load_ts is the latest file.

with latest_load as (
    select load_id
    from {{ source('bronze', 'raw_postal_code') }}
    order by load_ts desc
    limit 1
)

select
    r.postal_code::char(5)                  as plz,
    nullif(trim(r.place_name), '')          as place,
    nullif(trim(r.admin_name1), '')         as state,
    nullif(trim(r.admin_code1), '')         as state_code,
    nullif(trim(r.admin_name2), '')         as district,
    nullif(trim(r.admin_name3), '')         as county,
    nullif(trim(r.admin_code3), '')         as county_code,
    r.latitude::numeric(9, 6)               as lat,
    r.longitude::numeric(9, 6)              as lon,
    nullif(trim(r.accuracy), '')::smallint  as accuracy,
    r.row_number                            as source_row,
    r.load_id
from {{ source('bronze', 'raw_postal_code') }} as r
join latest_load using (load_id)
where r.country_code = 'DE'
