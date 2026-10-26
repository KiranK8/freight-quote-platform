-- Ranges of the same tariff must not overlap. Returns overlapping pairs.
select a.tariff_id, a.plz2_from, a.plz2_to, b.plz2_from as other_from, b.plz2_to as other_to
from {{ ref('tariff_zone_map') }} as a
join {{ ref('tariff_zone_map') }} as b
  on a.tariff_id = b.tariff_id
 and a.plz2_from < b.plz2_from
 and b.plz2_from <= a.plz2_to
