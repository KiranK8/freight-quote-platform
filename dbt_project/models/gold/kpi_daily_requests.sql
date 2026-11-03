{{ config(materialized='view') }}

-- Requests per day, split by channel, and the share whose price was shown at once
-- (without an analyst). Days without requests are not listed.

select
    d.date,
    d.year_month,
    count(*)                                                     as requests,
    count(*) filter (where r.channel_key = 1)                    as customer_requests,
    count(*) filter (where r.channel_key = 2)                    as guest_requests,
    count(*) filter (where r.options > 0)                        as priced_requests,
    count(*) filter (where r.shown_instantly)                    as shown_instantly,
    round(100.0 * count(*) filter (where r.shown_instantly)
          / nullif(count(*) filter (where r.options > 0), 0), 1) as instant_share_pct
from {{ ref('fact_rfq') }} as r
join {{ ref('dim_date') }} as d using (date_key)
group by d.date, d.year_month
