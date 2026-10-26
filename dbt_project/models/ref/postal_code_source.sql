-- The GeoNames load behind ref.postal_code: exactly one row. pricing_engine/geo.py
-- compares it with ref.distance_cache.postcode_load_id, so cached distances computed from
-- an older load are recomputed automatically after a reload and dbt build.

with current_load as (
    select distinct load_id from {{ ref('postal_code_place') }}
)

select
    b.load_id,
    min(b.load_ts)      as loaded_at,
    min(b.source_file)  as source_file,
    count(*)            as source_rows
from {{ source('bronze', 'raw_postal_code') }} as b
join current_load using (load_id)
group by b.load_id
