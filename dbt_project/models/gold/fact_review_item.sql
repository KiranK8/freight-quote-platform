-- One row per review item (ops.review_queue): data quality problems from the pipeline and
-- quotes waiting for approval. Only kind, reason and timing - never the item's detail.

select
    item_id,
    entity,
    reason_code,
    coalesce(detail ->> 'origin', case when entity in ('QUOTE', 'RFQ') then 'quote_api'
                                       else 'data_pipeline' end)        as origin,
    {{ local_date_key('created_at') }}                                  as created_date_key,
    case when resolved_at is null then -1
         else {{ local_date_key('resolved_at') }} end                   as resolved_date_key,
    resolved_at is null                                                 as is_open,
    split_part(coalesce(resolution, ''), ':', 1)                        as resolution,
    round((extract(epoch from coalesce(resolved_at, now()) - created_at) / 3600)::numeric, 2)
                                                                        as hours_open,
    created_at,
    resolved_at
from {{ source('workflow', 'review_queue') }}
