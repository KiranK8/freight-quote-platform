-- A foreign place name must never equal a German place name (it would hide that place).
select f.name, s.plz, s.place
from {{ ref('foreign_place') }} as f
join {{ ref('ref_location_search') }} as s
  on s.name_ae = {{ normalize_place('f.name', 'ae') }}
  or s.name_a = {{ normalize_place('f.name', 'a') }}
