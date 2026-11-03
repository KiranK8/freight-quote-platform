-- One row per price line of a quote version (quote.quote_line), with the keys of its quote.

select
    ql.quote_id,
    ql.version,
    ql.line_no,
    fq.date_key,
    fq.customer_key,
    fq.lane_key,
    fq.service_key,
    fq.status_key,
    coalesce(ct.charge_type_key, -1)   as charge_type_key,
    ql.charge_code,
    ql.basis,
    ql.rate,
    ql.quantity,
    ql.unit,
    ql.amount_eur,
    ql.vat_rate,
    fq.is_latest_version
from {{ source('quote', 'quote_line') }} as ql
join {{ ref('fact_quote') }} as fq using (quote_id, version)
left join {{ ref('dim_charge_type') }} as ct on ct.charge_code = ql.charge_code
