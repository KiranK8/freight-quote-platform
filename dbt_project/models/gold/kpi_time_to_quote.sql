{{ config(materialized='view') }}

-- How long customers wait for a price, per month (current quote versions only):
-- p50 / p90 of request -> price shown, and of request -> analyst decision for quotes that
-- needed approval (hours).

select
    d.year_month,
    count(*) filter (where q.hours_to_quote is not null)                         as quotes_shown,
    percentile_cont(0.5) within group (order by q.hours_to_quote)                as hours_to_quote_p50,
    percentile_cont(0.9) within group (order by q.hours_to_quote)                as hours_to_quote_p90,
    count(*) filter (where q.hours_to_decision is not null)                      as decisions,
    percentile_cont(0.5) within group (order by q.hours_to_decision)             as hours_to_decision_p50,
    percentile_cont(0.9) within group (order by q.hours_to_decision)             as hours_to_decision_p90
from {{ ref('fact_quote') }} as q
join {{ ref('dim_date') }} as d using (date_key)
where q.version = 1
group by d.year_month
