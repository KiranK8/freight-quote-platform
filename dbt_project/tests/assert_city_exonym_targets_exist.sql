-- Every English name points to a place of the location search (name and state).
select e.exonym, e.city, e.state
from {{ ref('city_exonym') }} as e
where not exists (
    select 1 from {{ ref('ref_location_search') }} as s
    where s.place = e.city and s.state = e.state
)
