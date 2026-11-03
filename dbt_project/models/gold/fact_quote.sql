-- One row per quote version (quote.quote): what was offered, at what margin, how fast,
-- and how it ended. Amounts in EUR as stored by the engine (never recalculated here).
--   shown_instantly   price shown at once, without an analyst (within one minute)
--   needed_approval   the engine sent it to the approval queue (decision reasons)
--   approval_result   APPROVED / REJECTED / PENDING / NOT_NEEDED
--   hours_to_quote    request -> price shown to the customer (also after an approval)
--   hours_to_decision request -> the analyst's decision (only quotes that needed approval)
--   outcome           WON (accepted), LOST (declined, expired, withdrawn), OPEN
--   is_latest_version the current version of the quote (repricing makes new versions)

with events as (
    select
        quote_id,
        version,
        min(at) filter (where event in ('APPROVED', 'REJECTED'))  as decided_at,
        bool_or(event = 'REJECTED')                                as rejected
    from {{ source('quote', 'quote_event') }}
    group by quote_id, version
),

quotes as (
    select
        q.*,
        r.pickup_plz,
        r.delivery_plz,
        (r.user_id is not null or r.customer_id is not null)       as is_customer,
        max(q.version) over (partition by q.quote_id) = q.version  as is_latest_version,
        e.decided_at,
        coalesce(e.rejected, false)                                as rejected
    from {{ source('quote', 'quote') }} as q
    join {{ source('quote', 'rfq') }} as r using (rfq_id)
    left join events as e using (quote_id, version)
)

select
    q.quote_id,
    q.version,
    q.rfq_id,
    {{ local_date_key('q.created_at') }}                           as date_key,
    coalesce(ck.customer_key, -1)                                  as customer_key,
    coalesce(l.lane_key, -1)                                       as lane_key,
    coalesce(s.service_key, -1)                                    as service_key,
    coalesce(st.status_key, -1)                                    as status_key,
    case when q.is_customer then 1 else 2 end                      as channel_key,
    q.status,
    st.outcome_group                                               as outcome,
    q.is_latest_version,
    q.price_source,
    q.hist_check,
    q.zone,
    q.distance_km,
    q.chargeable_weight_kg,
    q.ldm,
    q.net_amount_eur,
    q.vat_eur,
    q.gross_amount_eur,
    q.discount_eur,
    q.cost_estimate_eur,
    q.net_amount_eur - q.cost_estimate_eur                         as margin_eur,
    q.margin_pct,
    coalesce(jsonb_array_length(q.decision_reasons), 0)            as decision_reasons_count,
    coalesce(jsonb_array_length(q.decision_reasons), 0) > 0        as needed_approval,
    case
        when q.approved_at is not null then 'APPROVED'
        when q.rejected then 'REJECTED'
        when q.status = 'PENDING_APPROVAL' then 'PENDING'
        when coalesce(jsonb_array_length(q.decision_reasons), 0) > 0 then 'PENDING'
        else 'NOT_NEEDED'
    end                                                            as approval_result,
    (q.shown_at is not null and q.approved_at is null
        and q.shown_at <= q.created_at + interval '1 minute')      as shown_instantly,
    round((extract(epoch from q.shown_at - q.created_at) / 3600)::numeric, 3)  as hours_to_quote,
    round((extract(epoch from q.decided_at - q.created_at) / 3600)::numeric, 3) as hours_to_decision,
    q.created_at,
    q.shown_at,
    q.accepted_at
from quotes as q
{{ customer_key_join('q.customer_id', 'q.created_at') }}
left join {{ ref('dim_lane') }} as l
    on l.from_plz2 = left(q.pickup_plz, 2) and l.to_plz2 = left(q.delivery_plz, 2)
left join {{ ref('dim_service') }} as s
    on s.service_level = q.service_level and s.service_type = q.service_type
left join {{ ref('dim_status') }} as st on st.status = q.status
