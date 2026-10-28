{{ config(alias='lane_price_history') }}

-- Price history per lane group: p10 / median / p90 of the measure (percentile_cont,
-- rounded half-up to cents) over the shipments not excluded in
-- ref.lane_price_history_detail. Published only with at least min_shipments shipments
-- (history_rule valid on history_as_of). Phase 7 compares a new price with this band:
-- the customer's own row first (p10/median/p90: net base after the customer's discount),
-- else the ALL row with the band of standard-list equivalents (list_p10/list_median/
-- list_p90, decision 90: base before discount converted to the standard list, so customers
-- with different discounts and own price lists are comparable).

with used as (
    select *
    from {{ ref('ref_lane_price_history_detail') }}
    where not is_excluded
),

rule as (
    select r.rule_id, r.min_shipments, r.low_percentile, r.high_percentile
    from {{ source('rules', 'history_rule') }} as r
    where r.rule_id in (select distinct history_rule_id from used)
),

stats as (
    select
        u.scope,
        u.customer_no,
        u.from_plz2,
        u.to_plz2,
        u.service_type,
        u.band_code,
        u.measure,
        u.history_rule_id,
        u.history_as_of,
        u.window_from,
        u.window_to,
        count(*) as n,
        percentile_cont(r.low_percentile / 100) within group (order by u.measure_value) as p10,
        percentile_cont(0.5) within group (order by u.measure_value) as median,
        percentile_cont(r.high_percentile / 100) within group (order by u.measure_value) as p90,
        percentile_cont(r.low_percentile / 100) within group (order by u.list_measure_value)
            as list_p10,
        percentile_cont(0.5) within group (order by u.list_measure_value) as list_median,
        percentile_cont(r.high_percentile / 100) within group (order by u.list_measure_value)
            as list_p90,
        min(u.measure_value) as min_value,
        max(u.measure_value) as max_value,
        r.min_shipments
    from used as u
    join rule as r on r.rule_id = u.history_rule_id
    group by u.scope, u.customer_no, u.from_plz2, u.to_plz2, u.service_type, u.band_code,
             u.measure, u.history_rule_id, u.history_as_of, u.window_from, u.window_to,
             r.low_percentile, r.high_percentile, r.min_shipments
)

select
    scope::text                                   as scope,
    customer_no::text                             as customer_no,
    from_plz2::text                               as from_plz2,
    to_plz2::text                                 as to_plz2,
    service_type::text                            as service_type,
    band_code::text                               as band_code,
    measure::text                                 as measure,
    n::integer                                    as n,
    round(p10::numeric, 2)::numeric(12, 2)        as p10,
    round(median::numeric, 2)::numeric(12, 2)     as median,
    round(p90::numeric, 2)::numeric(12, 2)        as p90,
    round(list_p10::numeric, 2)::numeric(12, 2)   as list_p10,
    round(list_median::numeric, 2)::numeric(12, 2) as list_median,
    round(list_p90::numeric, 2)::numeric(12, 2)   as list_p90,
    min_value::numeric(12, 4)                     as min_value,
    max_value::numeric(12, 4)                     as max_value,
    min_shipments::integer                        as min_shipments,
    history_rule_id::text                         as history_rule_id,
    history_as_of::date                           as history_as_of,
    window_from::date                             as window_from,
    window_to::date                               as window_to
from stats
where n >= min_shipments
