{{ config(materialized='view') }}

-- How often a quote is outside the price history of its lane (hist_check), per month.

select
    d.year_month,
    count(*)                                                        as quotes,
    count(*) filter (where q.hist_check = 'WITHIN')                 as within,
    count(*) filter (where q.hist_check = 'BELOW')                  as below,
    count(*) filter (where q.hist_check = 'ABOVE')                  as above,
    count(*) filter (where q.hist_check not in ('WITHIN', 'BELOW', 'ABOVE')
                      or q.hist_check is null)                      as no_history,
    round(100.0 * count(*) filter (where q.hist_check in ('BELOW', 'ABOVE'))
          / nullif(count(*) filter (where q.hist_check in ('WITHIN', 'BELOW', 'ABOVE')), 0), 1)
                                                                    as deviation_share_pct
from {{ ref('fact_quote') }} as q
join {{ ref('dim_date') }} as d using (date_key)
where q.version = 1
group by d.year_month
