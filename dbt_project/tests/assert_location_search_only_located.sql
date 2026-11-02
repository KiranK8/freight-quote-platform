-- Only located GeoNames places in the search list: organisation names (large customer
-- postcodes) never have a coordinate accuracy and must not appear (decision 39).
select s.plz, s.place
from {{ ref('ref_location_search') }} as s
where not exists (
    select 1 from {{ ref('postal_code_place') }} as p
    where p.plz = s.plz and p.place = s.place and p.accuracy is not null
)
