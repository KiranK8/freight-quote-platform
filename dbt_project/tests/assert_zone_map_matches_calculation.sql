{{ config(severity='warn') }}
-- Warns when the stored zone map differs from a fresh calculation with today's rules
-- (depot postcode centroid, area centroid, haversine x DETOUR_FACTOR rounded half-up,
-- at least MIN_DISTANCE_KM, zone from ref.zone_band). A difference is not an error:
-- the map is a fixed appendix of the price list; regenerate it only if the business
-- agrees (scripts/generate_zone_map.py).

with rules as (
    select
        max(value) filter (where rule_code = 'DETOUR_FACTOR')   as factor,
        max(value) filter (where rule_code = 'MIN_DISTANCE_KM') as min_km
    from ref.conversion_rule
    where valid_from <= current_date and (valid_to is null or current_date < valid_to)
),

depot as (
    select p.lat, p.lon
    from {{ ref('depot') }} as d
    join {{ ref('postal_code') }} as p on p.plz = d.plz
    where d.depot_id = 'HAM'
),

fresh as (
    select
        c.area as plz2,
        greatest(
            round(
                (2 * 6371.0088 * asin(sqrt(
                    power(sin(radians(c.lat - depot.lat) / 2), 2)
                    + cos(radians(depot.lat)) * cos(radians(c.lat))
                    * power(sin(radians(c.lon - depot.lon) / 2), 2)
                )))::numeric(12, 3) * rules.factor
            ),
            rules.min_km
        )::integer as km
    from {{ ref('plz_area_centroid') }} as c
    cross join depot
    cross join rules
    where c.level = 'PLZ2'
),

fresh_zone as (
    select f.plz2, f.km, b.zone
    from fresh as f
    join ref.zone_band as b
      on b.tariff_id = 'STANDARD'
     and b.valid_from <= current_date and (b.valid_to is null or current_date < b.valid_to)
     and f.km > b.km_from and (b.km_to is null or f.km <= b.km_to)
)

select m.plz2_from as plz2, m.zone as stored_zone, z.zone as fresh_zone,
       m.km_from_depot as stored_km, z.km as fresh_km
from {{ ref('tariff_zone_map') }} as m
left join fresh_zone as z on z.plz2 = m.plz2_from
where z.zone is distinct from m.zone
