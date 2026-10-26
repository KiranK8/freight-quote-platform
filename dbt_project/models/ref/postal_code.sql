-- One row per German postcode in GeoNames.
--
-- Postcodes with located places (silver.postal_code_located): their own centroid and
-- names, location_accuracy EXACT.
-- Postcodes without any located place (mostly large customer postcodes named after an
-- organisation, some ordinary ones): the postcode exists, but no name or coordinate of
-- its own is kept. Location and city come from the PLZ3 area centre (else PLZ2),
-- location_accuracy says which, all_places is empty (decision 39).
-- review_required / review_reason come from the seed postcode_exception (decision 40).

with all_postcodes as (
    select
        plz,
        mode() within group (order by state)             as state,
        mode() within group (order by county)            as county
    from {{ ref('postal_code_place') }}
    group by plz
),

located as (
    select * from {{ ref('postal_code_located') }}
),

plz3 as (
    select area, lat, lon, main_city from {{ ref('plz_area_centroid') }} where level = 'PLZ3'
),

plz2 as (
    select area, lat, lon, main_city from {{ ref('plz_area_centroid') }} where level = 'PLZ2'
)

select
    a.plz,
    coalesce(l.primary_city, p3.main_city, p2.main_city)        as primary_city,
    coalesce(l.all_places, '{}'::text[])                         as all_places,
    a.state,
    a.county,
    coalesce(l.lat, p3.lat, p2.lat)                              as lat,
    coalesce(l.lon, p3.lon, p2.lon)                              as lon,
    case
        when l.plz is not null then 'EXACT'
        when p3.area is not null then 'PLZ3_CENTROID'
        when p2.area is not null then 'PLZ2_CENTROID'
    end                                                          as location_accuracy,
    left(a.plz, 2)                                               as plz2,
    left(a.plz, 3)                                               as plz3,
    i.plz is not null                                            as is_island,
    coalesce(i.surcharge_applies, false)                         as island_surcharge,
    e.plz is not null                                            as review_required,
    e.reason                                                     as review_reason,
    l.accuracy,
    l.plz is not null                                            as has_located_place,
    coalesce(l.place_count, 0)                                   as place_count
from all_postcodes as a
left join located as l using (plz)
left join plz3 as p3 on p3.area = left(a.plz, 3)
left join plz2 as p2 on p2.area = left(a.plz, 2)
left join {{ ref('island_postcode') }} as i on i.plz = a.plz
left join {{ ref('postcode_exception') }} as e on e.plz = a.plz
