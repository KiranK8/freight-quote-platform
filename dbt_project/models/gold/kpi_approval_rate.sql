{{ config(materialized='view') }}

-- Quotes that needed an analyst, per month: approved, rejected, still waiting, and the
-- approval rate (approved / decided).

select
    d.year_month,
    count(*) filter (where q.needed_approval)                          as needed_approval,
    count(*) filter (where q.approval_result = 'APPROVED')             as approved,
    count(*) filter (where q.approval_result = 'REJECTED')             as rejected,
    count(*) filter (where q.approval_result = 'PENDING')              as pending,
    round(100.0 * count(*) filter (where q.approval_result = 'APPROVED')
          / nullif(count(*) filter (where q.approval_result in ('APPROVED', 'REJECTED')), 0), 1)
                                                                       as approval_rate_pct
from {{ ref('fact_quote') }} as q
join {{ ref('dim_date') }} as d using (date_key)
where q.version = 1
group by d.year_month
