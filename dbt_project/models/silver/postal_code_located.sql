-- One row per postcode that has at least one located place (a GeoNames place with a
-- coordinate accuracy). Only located places are used for names and coordinates:
-- organisation names (large customer postcodes) never have an accuracy, so they cannot
-- appear here (decision 39).
--
-- primary_city: the located place name that starts the most other names of the postcode
-- (a city with its districts: "Hamburg" starts "Hamburg Neustadt", ...); if no name
-- starts another one, the located place listed first in the GeoNames file.

with located as (
    select * from {{ ref('postal_code_place') }}
    where accuracy is not null
),

prefix_counts as (
    select p.plz, p.place, count(q.place) as districts
    from located as p
    join located as q
      on q.plz = p.plz
     and q.place like p.place || ' %'
    group by p.plz, p.place
),

city_with_districts as (
    select distinct on (plz) plz, place
    from prefix_counts
    order by plz, districts desc, place
),

first_listed as (
    select distinct on (plz) plz, place
    from located
    order by plz, source_row
)

select
    l.plz,
    coalesce(max(c.place), max(f.place))                 as primary_city,
    array_agg(distinct l.place order by l.place)         as all_places,
    avg(l.lat)::numeric(9, 6)                            as lat,
    avg(l.lon)::numeric(9, 6)                            as lon,
    min(l.accuracy)                                      as accuracy,
    count(*)                                             as place_count
from located as l
left join city_with_districts as c using (plz)
left join first_listed as f using (plz)
group by l.plz
