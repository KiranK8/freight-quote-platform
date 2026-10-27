-- Price history: p10 <= median <= p90, n >= min_shipments of the rule, min <= p10 and
-- p90 <= max, and n equals the used shipments in the detail table.

with used as (
    select scope, customer_no, from_plz2, to_plz2, service_type, band_code, count(*) as n_used
    from {{ ref('ref_lane_price_history_detail') }}
    where not is_excluded
    group by 1, 2, 3, 4, 5, 6
)

select h.*
from {{ ref('ref_lane_price_history') }} as h
left join used as u
  on u.scope = h.scope and u.customer_no is not distinct from h.customer_no
 and u.from_plz2 = h.from_plz2 and u.to_plz2 = h.to_plz2
 and u.service_type = h.service_type and u.band_code = h.band_code
where not (h.p10 <= h.median and h.median <= h.p90)
   or h.n < h.min_shipments
   or round(h.min_value, 2) > h.p10 or h.p90 > round(h.max_value, 2)
   or u.n_used is distinct from h.n
