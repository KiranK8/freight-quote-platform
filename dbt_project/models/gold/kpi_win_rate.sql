{{ config(materialized='view') }}

-- Win rate per month and channel: requests with an accepted option / requests decided
-- (won or lost). Open requests and requests without a price are listed, not counted.

select
    d.year_month,
    c.channel,
    count(*)                                              as requests,
    count(*) filter (where r.outcome = 'WON')             as won,
    count(*) filter (where r.outcome = 'LOST')            as lost,
    count(*) filter (where r.outcome = 'OPEN')            as open,
    count(*) filter (where r.outcome = 'NO_PRICE')        as no_price,
    round(100.0 * count(*) filter (where r.outcome = 'WON')
          / nullif(count(*) filter (where r.outcome in ('WON', 'LOST')), 0), 1)  as win_rate_pct
from {{ ref('fact_rfq') }} as r
join {{ ref('dim_date') }} as d using (date_key)
join {{ ref('dim_channel') }} as c using (channel_key)
group by d.year_month, c.channel
