-- One row per postcode and place.
select plz, place, count(*)
from {{ ref('ref_location_search') }}
group by plz, place
having count(*) > 1
