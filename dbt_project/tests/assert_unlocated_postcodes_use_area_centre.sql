-- Postcodes without any located place keep no name or coordinate of their own: they use
-- an area centre (location_accuracy PLZ3_CENTROID or PLZ2_CENTROID) and an empty
-- all_places. Postcodes with located places are EXACT. Returns rows that break this.

select plz, has_located_place, location_accuracy, cardinality(all_places) as places
from {{ ref('postal_code') }}
where (not has_located_place
       and (location_accuracy not in ('PLZ3_CENTROID', 'PLZ2_CENTROID')
            or cardinality(all_places) <> 0))
   or (has_located_place and location_accuracy <> 'EXACT')
