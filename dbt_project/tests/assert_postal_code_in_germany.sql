-- Every postcode centroid lies inside Germany's bounding box
-- (latitude 47.2 to 55.1, longitude 5.8 to 15.1). Returns the rows outside.
select plz, primary_city, lat, lon from {{ ref('postal_code') }}
where lat not between 47.2 and 55.1
   or lon not between 5.8 and 15.1
