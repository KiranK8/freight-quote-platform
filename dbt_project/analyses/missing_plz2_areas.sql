-- Report: which two-digit postcode areas 00-99 do not exist in Germany (no postcode in
-- ref.postal_code). Computed from the data, not hard-coded.
-- Show it with:  .\scripts\dbt.ps1 show --select missing_plz2_areas --limit 100
select lpad(n::text, 2, '0') as plz2
from generate_series(0, 99) as n
where lpad(n::text, 2, '0') not in (select distinct plz2 from {{ ref('postal_code') }})
order by 1
