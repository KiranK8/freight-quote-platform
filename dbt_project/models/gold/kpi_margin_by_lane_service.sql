{{ config(materialized='view') }}

-- Margin of the current quote versions by lane and service (quotes with a cost estimate).

select
    l.lane,
    l.zone,
    s.service_level,
    s.service_type,
    count(*)                                         as quotes,
    round(avg(q.margin_pct), 2)                      as avg_margin_pct,
    round(sum(q.margin_eur), 2)                      as margin_eur,
    round(sum(q.net_amount_eur), 2)                  as net_eur
from {{ ref('fact_quote') }} as q
join {{ ref('dim_lane') }} as l using (lane_key)
join {{ ref('dim_service') }} as s using (service_key)
where q.is_latest_version and q.cost_estimate_eur is not null
group by l.lane, l.zone, s.service_level, s.service_type
