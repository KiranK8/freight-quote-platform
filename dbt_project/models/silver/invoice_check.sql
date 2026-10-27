-- Each invoice line compared with the shipment's agreed net total (shipment file), with a
-- guess why they differ:
--   FORGOTTEN_DISCOUNT  invoice - agreed = the shipment's discount
--   DOUBLE_SURCHARGE    invoice - agreed = one extra, the diesel or the toll amount
--   MANUAL_REDUCTION    invoice = agreed - 10 %
--   UNEXPLAINED         any other difference
-- Differences are WARN and go to the review queue (entity INVOICE).

with lines as (
    select * from {{ ref('invoice_line') }}
),

shipments as (
    select shipment_no, customer_no, net_total, discount, diesel, toll
    from {{ ref('shipment') }}
    where is_counted
),

extras as (
    select shipment_no, array_agg(amount) as amounts
    from {{ ref('shipment_extra') }}
    where is_counted and amount is not null
    group by shipment_no
),

compared as (
    select
        l.*,
        s.net_total as agreed_net,
        l.net - s.net_total as difference,
        s.customer_no as shipment_customer_no,
        s.discount,
        s.diesel,
        s.toll,
        x.amounts as extra_amounts
    from lines as l
    left join shipments as s using (shipment_no)
    left join extras as x using (shipment_no)
),

guessed as (
    select
        c.*,
        case
            when c.agreed_net is null then 'SHIPMENT_UNKNOWN'
            when c.difference = 0 then 'OK'
            when c.difference = c.discount and c.discount > 0 then 'FORGOTTEN_DISCOUNT'
            when c.difference > 0 and (c.difference = any(c.extra_amounts) or c.difference = c.diesel
                                       or c.difference = c.toll) then 'DOUBLE_SURCHARGE'
            when c.net = round(c.agreed_net * 0.9, 2) then 'MANUAL_REDUCTION'
            else 'UNEXPLAINED'
        end as reason_guess
    from compared as c
)

select
    invoice_no,
    invoice_date,
    customer_no,
    shipment_no,
    net as invoiced_net,
    agreed_net,
    difference,
    reason_guess,
    reason_guess not in ('OK', 'SHIPMENT_UNKNOWN') as needs_review,
    source_file,
    source_row,
    load_id,
    case
        when dq_status = 'ERROR' or reason_guess = 'SHIPMENT_UNKNOWN' then 'ERROR'
        when dq_status = 'WARN' or reason_guess <> 'OK' then 'WARN'
        else 'OK'
    end as dq_status,
    dq_reasons
        || case when reason_guess = 'SHIPMENT_UNKNOWN' then array['SHIPMENT_UNKNOWN'] else array[]::text[] end
        || case when reason_guess not in ('OK', 'SHIPMENT_UNKNOWN') then array['INVOICE_' || reason_guess]
                else array[]::text[] end
        || case when shipment_customer_no is distinct from customer_no and shipment_customer_no is not null
                then array['CUSTOMER_DIFFERS_FROM_SHIPMENT'] else array[]::text[] end
        as dq_reasons
from guessed
