{{ config(alias='lane_price_history_detail') }}

-- Every shipment of the history window in every lane group it belongs to, with the value
-- used and why it is excluded (decision 63):
--   window   the 12 months (history_rule.lookback_months) up to and including history_as_of
--   scopes   CUSTOMER (the shipment's customer) and ALL (every customer)
--   lane     from PLZ2, to PLZ2, service type, history band (ref.history_weight_band)
--   measure  net base freight per 100 kg (GROUPAGE, PART_LOAD) or per road km (FTL); the
--            list measure is its standard-list equivalent (decision 90, compared in
--            scope ALL; see silver.shipment_priced)
--   excluded DQ_NOT_OK (dq_status WARN or ERROR), PER_SHIPMENT_PRICE (groupage <= 100 kg),
--            NO_BAND, OUTLIER_MAD (decision 71: in groups with at least outlier_min_lane_n
--            shipments, more than outlier_mad_factor x MAD AND more than
--            outlier_min_deviation_pct percent away from the group median)

{% set as_of = "date '" ~ var('history_as_of') ~ "'" %}

with rule as (
    select *
    from {{ source('rules', 'history_rule') }}
    where valid_from <= {{ as_of }} and (valid_to is null or {{ as_of }} < valid_to)
),

window_bounds as (
    select
        rule_id,
        ({{ as_of }} + 1 - make_interval(months => lookback_months))::date as window_from,
        ({{ as_of }} + 1)::date as window_to
    from rule
),

in_window as (
    select p.*, w.rule_id, w.window_from, w.window_to
    from {{ ref('shipment_priced') }} as p
    cross join window_bounds as w
    where p.ship_date >= w.window_from and p.ship_date < w.window_to
),

scoped as (
    select 'CUSTOMER' as scope, customer_no as scope_customer_no, i.*
    from in_window as i
    where customer_no is not null
    union all
    select 'ALL', null, i.*
    from in_window as i
),

pre_excluded as (
    select
        s.*,
        case
            when s.dq_status <> 'OK' then 'DQ_NOT_OK'
            when s.is_per_shipment_price then 'PER_SHIPMENT_PRICE'
            when s.band_code is null or s.measure_value is null then 'NO_BAND'
        end as pre_reason
    from scoped as s
),

group_median as (
    select scope, scope_customer_no, from_plz2, to_plz2, service_type, band_code,
           percentile_cont(0.5) within group (order by measure_value) as lane_median
    from pre_excluded
    where pre_reason is null
    group by scope, scope_customer_no, from_plz2, to_plz2, service_type, band_code
),

deviation as (
    select e.*, m.lane_median, abs(e.measure_value - m.lane_median::numeric) as abs_deviation
    from pre_excluded as e
    left join group_median as m
        on m.scope = e.scope
       and m.scope_customer_no is not distinct from e.scope_customer_no
       and m.from_plz2 = e.from_plz2 and m.to_plz2 = e.to_plz2
       and m.service_type = e.service_type and m.band_code = e.band_code
),

group_mad as (
    select scope, scope_customer_no, from_plz2, to_plz2, service_type, band_code,
           percentile_cont(0.5) within group (order by abs_deviation) as mad,
           count(*) as lane_n
    from deviation
    where pre_reason is null
    group by scope, scope_customer_no, from_plz2, to_plz2, service_type, band_code
)

select
    d.scope::text                                           as scope,
    d.scope_customer_no::text                               as customer_no,
    d.from_plz2::text                                       as from_plz2,
    d.to_plz2::text                                         as to_plz2,
    d.service_type::text                                    as service_type,
    d.band_code::text                                       as band_code,
    d.shipment_no::text                                     as shipment_no,
    d.ship_date::date                                       as ship_date,
    d.measure::text                                         as measure,
    d.measure_value::numeric(12, 4)                         as measure_value,
    d.list_measure_value::numeric(12, 4)                    as list_measure_value,
    round(d.lane_median::numeric, 4)::numeric(12, 4)        as lane_median,
    round(g.mad::numeric, 4)::numeric(12, 4)                as lane_mad,
    g.lane_n::integer                                       as lane_n,
    (coalesce(d.pre_reason,
        case when {{ outlier_condition('d', 'g') }}
             then 'OUTLIER_MAD' end) is not null)::boolean  as is_excluded,
    coalesce(d.pre_reason,
        case when {{ outlier_condition('d', 'g') }}
             then 'OUTLIER_MAD' end)::text                  as exclude_reason,
    d.rule_id::text                                         as history_rule_id,
    {{ as_of }}::date                                       as history_as_of,
    d.window_from::date                                     as window_from,
    d.window_to::date                                       as window_to,
    d.source_file::text                                     as source_file,
    d.source_row::integer                                   as source_row
from deviation as d
left join group_mad as g
    on g.scope = d.scope
   and g.scope_customer_no is not distinct from d.scope_customer_no
   and g.from_plz2 = d.from_plz2 and g.to_plz2 = d.to_plz2
   and g.service_type = d.service_type and g.band_code = d.band_code
