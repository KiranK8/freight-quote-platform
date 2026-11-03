{{ config(materialized='view') }}

-- Invoices against the agreed price, per month: how many differ and by how much.

select
    d.year_month,
    count(*)                                                  as invoice_lines,
    count(*) filter (where i.has_difference)                  as with_difference,
    round(100.0 * count(*) filter (where i.has_difference) / nullif(count(*), 0), 1)
                                                              as difference_share_pct,
    round(sum(i.difference), 2)                               as difference_eur,
    round(sum(i.difference) filter (where i.difference > 0), 2)  as invoiced_too_much_eur,
    round(sum(i.difference) filter (where i.difference < 0), 2)  as invoiced_too_little_eur
from {{ ref('fact_invoice') }} as i
join {{ ref('dim_date') }} as d using (date_key)
group by d.year_month
