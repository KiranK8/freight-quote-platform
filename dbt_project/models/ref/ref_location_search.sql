{{ config(
    alias='location_search',
    post_hook=[
        "create index if not exists location_search_ae_trgm on {{ this }} using gin (name_ae gin_trgm_ops)",
        "create index if not exists location_search_a_trgm on {{ this }} using gin (name_a gin_trgm_ops)",
        "create index if not exists location_search_ae_prefix on {{ this }} (name_ae text_pattern_ops)",
        "create index if not exists location_search_a_prefix on {{ this }} (name_a text_pattern_ops)",
        "create index if not exists location_search_plz on {{ this }} (plz text_pattern_ops)",
    ]
) }}

-- Search list of the website's "Postcode or city" field (contract 1.7, decision 132): one
-- row per postcode and LOCATED place (a GeoNames place with a coordinate accuracy, the
-- same rule as silver.postal_code_located - organisation names never appear, decision 39).
--
-- city_rank: 1 = the postcode nearest to the centre of all postcodes of the same city in
-- the same state (the "central" postcode offered first); city_postcodes: how many
-- postcodes that city has ("show all N postcodes").
-- name_ae / name_a: the place name normalised two ways (macro normalize_place), searched
-- by prefix (text_pattern_ops) and by similarity for typing errors (pg_trgm GIN).

with located as (
    select distinct p.plz, p.place
    from {{ ref('postal_code_place') }} as p
    where p.accuracy is not null
),

postcode as (
    select plz, primary_city, state, lat, lon
    from {{ ref('postal_code') }}
    where location_accuracy = 'EXACT'
),

rows as (
    select
        l.plz,
        l.place,
        pc.primary_city                          as city,
        pc.state,
        pc.lat,
        pc.lon
    from located as l
    join postcode as pc using (plz)
),

centre as (
    select place, state, avg(lat) as lat, avg(lon) as lon, count(distinct plz) as n
    from rows
    group by place, state
)

select
    r.plz::text                                                  as plz,
    r.place,
    r.city,
    coalesce(r.state, '')                                        as state,
    r.lat,
    r.lon,
    {{ normalize_place('r.place', 'ae') }}                       as name_ae,
    {{ normalize_place('r.place', 'a') }}                        as name_a,
    r.place = r.city                                             as is_main_place,
    c.n::int                                                     as city_postcodes,
    row_number() over (
        partition by r.place, r.state
        -- equirectangular distance: longitude scaled by cos 51 degrees
        order by power(r.lat - c.lat, 2) + power((r.lon - c.lon) * 0.63, 2), r.plz
    )::int                                                       as city_rank
from rows as r
join centre as c on c.place = r.place and c.state is not distinct from r.state
