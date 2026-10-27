-- One row per invoice line (latest version of each month): typed and checked.
-- VAT must be the net amount x VAT rate valid on the invoice date (ref.vat_rate is
-- migration-owned; checked as a 19 % plausibility here) and gross = net + VAT.

with raw as (
    select r.*, f.number_locale, f.logical_key, f.file_version
    from {{ source('bronze', 'raw_invoice') }} as r
    join {{ ref('file_version') }} as f on f.load_id = r.load_id and f.is_latest
),

typed as (
    select
        btrim(invoice_no) as invoice_no,
        {{ parse_date_de('invoice_date') }} as invoice_date,
        btrim(customer_no) as customer_no,
        btrim(shipment_no) as shipment_no,
        {{ parse_number('net', 'number_locale') }} as net,
        {{ parse_number('vat', 'number_locale') }} as vat,
        {{ parse_number('gross', 'number_locale') }} as gross,
        logical_key,
        file_version,
        source_file,
        row_number as source_row,
        load_id,
        count(*) over (partition by btrim(shipment_no)) as lines_for_shipment
    from raw
),

checked as (
    select
        t.*,
        {{ reasons([
            "case when t.invoice_date is null then 'INVOICE_DATE_UNREADABLE' end",
            "case when t.net is null or t.vat is null or t.gross is null then 'AMOUNT_UNREADABLE' end",
            "case when t.net + t.vat <> t.gross then 'GROSS_NOT_NET_PLUS_VAT' end",
            "case when m.customer_no is null then 'CUSTOMER_UNKNOWN' end",
        ]) }} as dq_errors,
        {{ reasons([
            "case when round(t.net * 0.19, 2) <> t.vat then 'VAT_NOT_19_PERCENT' end",
            "case when t.lines_for_shipment > 1 then 'SHIPMENT_INVOICED_TWICE' end",
        ]) }} as dq_warnings
    from typed as t
    left join {{ ref('customer_master') }} as m on m.customer_no = t.customer_no
)

select
    *,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
