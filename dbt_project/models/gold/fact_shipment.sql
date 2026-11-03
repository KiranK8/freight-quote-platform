-- One row per counted shipment of the history (silver.shipment, duplicates removed): what
-- was really carried and charged - the base of the price history and the cost model.

select
    s.shipment_no,
    coalesce(to_char(s.ship_date, 'YYYYMMDD')::int, -1)   as date_key,
    coalesce(ck.customer_key, -1)                          as customer_key,
    coalesce(l.lane_key, -1)                               as lane_key,
    coalesce(sv.service_key, -1)                           as service_key,
    s.zone,
    s.pallets,
    s.actual_kg,
    s.chargeable_kg,
    s.ldm,
    s.base_freight,
    s.discount,
    s.net_freight,
    s.diesel,
    s.toll,
    s.net_total,
    s.cost,
    s.net_total - s.cost                                   as margin_eur,
    case when s.net_total > 0
         then round((s.net_total - s.cost) / s.net_total * 100, 2) end  as margin_pct,
    s.dq_status
from {{ ref('shipment') }} as s
{{ customer_key_join('s.customer_no', 's.ship_date::timestamptz') }}
left join {{ ref('dim_lane') }} as l
    on l.from_plz2 = left(s.from_plz, 2) and l.to_plz2 = left(s.to_plz, 2)
left join {{ ref('dim_service') }} as sv
    on sv.service_level = coalesce(s.service_level, 'STANDARD') and sv.service_type = s.service_type
where s.is_counted
