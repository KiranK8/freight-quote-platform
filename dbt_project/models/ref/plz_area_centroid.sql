-- Centroid of every PLZ3 and PLZ2 area: the average of the centroids of its postcodes
-- that have located places (each postcode counts once). Large customer postcodes, often
-- on city-centre coordinates, do not pull the centroid. Used as location of postcodes
-- without located places and as the area point of the zone map. main_city is the city
-- that has the most located postcodes in the area.

with postcodes as (
    select * from {{ ref('postal_code_located') }}
),

areas as (
    select 'PLZ3' as level, left(plz, 3) as area, primary_city, lat, lon from postcodes
    union all
    select 'PLZ2' as level, left(plz, 2) as area, primary_city, lat, lon from postcodes
)

select
    level,
    area,
    avg(lat)::numeric(9, 6)                              as lat,
    avg(lon)::numeric(9, 6)                              as lon,
    count(*)                                             as postcode_count,
    mode() within group (order by primary_city)          as main_city
from areas
group by level, area
