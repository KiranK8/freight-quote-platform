-- Decision 39: every name stored in ref.postal_code (primary_city, all_places) and in the
-- zone map (main_city) is the name of a located GeoNames place. Organisation names
-- (large customer postcodes) never have a coordinate accuracy, so this keeps them out.
-- Returns every name that breaks the rule.

with located_names as (
    select distinct place as name
    from {{ ref('postal_code_place') }}
    where accuracy is not null
)

select 'postal_code.primary_city' as field, p.plz as key, p.primary_city as name
from {{ ref('postal_code') }} as p
where p.primary_city not in (select name from located_names)

union all

select 'postal_code.all_places', p.plz, u.name
from {{ ref('postal_code') }} as p
cross join lateral unnest(p.all_places) as u(name)
where u.name not in (select name from located_names)

union all

select 'tariff_zone_map.main_city', m.plz2_from, m.main_city
from {{ ref('tariff_zone_map') }} as m
where m.main_city not in (select name from located_names)
