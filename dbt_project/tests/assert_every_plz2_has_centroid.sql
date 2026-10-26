-- Every postcode area (first two digits) that occurs has a centroid.
-- Returns the areas without one.
select distinct p.plz2
from {{ ref('postal_code') }} as p
left join {{ ref('plz_area_centroid') }} as c
  on c.level = 'PLZ2' and c.area = p.plz2
where c.area is null
