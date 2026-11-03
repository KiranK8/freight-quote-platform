-- A lane = pair of two-digit postcode areas (pickup area -> delivery area), from quotes and
-- shipments. km = typical road distance of the lane (median of its quotes; empty for lanes
-- known only from the history); zone = most frequent tariff zone. lane_key -1 = unknown.

with pairs as (
    select left(r.pickup_plz, 2) as from_plz2, left(r.delivery_plz, 2) as to_plz2,
           q.distance_km, q.zone::int as zone
    from {{ source('quote', 'quote') }} as q
    join {{ source('quote', 'rfq') }} as r using (rfq_id)
    union all
    select left(from_plz, 2), left(to_plz, 2), null::numeric, zone::int
    from {{ ref('shipment') }}
    where is_counted and from_plz is not null and to_plz is not null
),

lanes as (
    select
        from_plz2,
        to_plz2,
        percentile_cont(0.5) within group (order by distance_km)  as median_km,
        mode() within group (order by zone)                         as zone,
        count(*)                                                    as uses
    from pairs
    group by from_plz2, to_plz2
)

select
    row_number() over (order by from_plz2, to_plz2)::int   as lane_key,
    from_plz2,
    to_plz2,
    from_plz2 || ' -> ' || to_plz2                         as lane,
    round(median_km::numeric, 0)::int                      as km,
    zone
from lanes

union all

select -1, null, null, 'unknown', null, null
