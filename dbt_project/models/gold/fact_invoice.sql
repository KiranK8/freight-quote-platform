-- One row per invoice line checked against the agreed price (silver.invoice_check):
-- difference = invoiced - agreed (positive: invoiced too much). Billing check page.

select
    i.invoice_no,
    i.shipment_no,
    coalesce(to_char(i.invoice_date, 'YYYYMMDD')::int, -1)   as date_key,
    coalesce(ck.customer_key, -1)                             as customer_key,
    i.invoiced_net,
    i.agreed_net,
    i.difference,
    case when i.agreed_net > 0
         then round(i.difference / i.agreed_net * 100, 2) end as difference_pct,
    coalesce(i.difference, 0) <> 0                            as has_difference,
    i.reason_guess,
    i.needs_review,
    i.dq_status
from {{ ref('invoice_check') }} as i
{{ customer_key_join('i.customer_no', 'i.invoice_date::timestamptz') }}
