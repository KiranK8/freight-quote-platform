-- One row per request (quote.rfq): who asked, which lane, how much goods, how many options
-- and how the request ended. No contact data (guests: only the channel).
--   outcome  WON (an option accepted), LOST (every option decided, none accepted),
--            OPEN (options still running), NO_PRICE (no option: rejected input or a
--            request the engine could not price)

with lines as (
    select rfq_id, count(*) as lines, sum(quantity) as packages,
           sum(coalesce(total_weight_kg, weight_per_unit_kg * quantity)) as weight_kg
    from {{ source('quote', 'rfq_line') }}
    group by rfq_id
),

options as (
    select
        rfq_id,
        count(*)                                          as options,
        bool_or(status = 'ACCEPTED')                      as won,
        bool_and(status in ('DECLINED', 'EXPIRED', 'WITHDRAWN'))  as all_decided,
        bool_or(shown_at is not null and approved_at is null)     as shown_instantly
    from (
        select distinct on (quote_id) *
        from {{ source('quote', 'quote') }}
        order by quote_id, version desc
    ) as latest
    group by rfq_id
)

select
    r.rfq_id,
    {{ local_date_key('r.submitted_at') }}                       as date_key,
    coalesce(to_char(r.pickup_date, 'YYYYMMDD')::int, -1)       as pickup_date_key,
    coalesce(ck.customer_key, -1)                                as customer_key,
    case when r.user_id is not null or r.customer_id is not null then 1 else 2 end
                                                                 as channel_key,
    coalesce(l.lane_key, -1)                                     as lane_key,
    r.status                                                     as request_status,
    r.language,
    coalesce(cardinality(r.requested_service_levels), 1)         as service_levels_requested,
    coalesce(li.lines, 0)                                        as lines,
    coalesce(li.packages, 0)                                     as packages,
    li.weight_kg,
    coalesce(o.options, 0)                                       as options,
    coalesce(o.shown_instantly, false)                           as shown_instantly,
    case
        when o.won then 'WON'
        when o.options is null then 'NO_PRICE'
        when o.all_decided then 'LOST'
        else 'OPEN'
    end                                                          as outcome,
    r.anonymised_at is not null                                  as is_anonymised,
    r.submitted_at
from {{ source('quote', 'rfq') }} as r
{{ customer_key_join('r.customer_id', 'r.submitted_at') }}
left join lines as li using (rfq_id)
left join options as o using (rfq_id)
left join {{ ref('dim_lane') }} as l
    on l.from_plz2 = left(r.pickup_plz, 2) and l.to_plz2 = left(r.delivery_plz, 2)
