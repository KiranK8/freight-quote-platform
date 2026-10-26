-- Which depot serves which postcode area (first two digits), with the depot postcode.

select
    c.plz2,
    c.depot_id,
    d.name  as depot_name,
    d.plz   as depot_plz
from {{ ref('depot_catchment') }} as c
join {{ ref('depot') }} as d using (depot_id)
