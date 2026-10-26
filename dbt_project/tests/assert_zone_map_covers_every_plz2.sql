-- Every postcode area that exists has exactly one zone in the zone map.
-- Returns areas with no zone or with more than one.
with areas as (
    select distinct plz2 from {{ ref('postal_code') }}
)
select a.plz2, count(m.zone) as zones
from areas as a
left join {{ ref('tariff_zone_map') }} as m
  on a.plz2 between m.plz2_from and m.plz2_to
group by a.plz2
having count(m.zone) <> 1
