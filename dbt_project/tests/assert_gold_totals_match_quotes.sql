-- Gold reports the same money as the quote tables: number of quote versions, net, VAT,
-- gross and cost totals are equal (a join error would duplicate or lose rows).
with gold as (
    select count(*) as n, sum(net_amount_eur) as net, sum(vat_eur) as vat,
           sum(gross_amount_eur) as gross, sum(cost_estimate_eur) as cost
    from {{ ref('fact_quote') }}
),
source as (
    select count(*) as n, sum(net_amount_eur) as net, sum(vat_eur) as vat,
           sum(gross_amount_eur) as gross, sum(cost_estimate_eur) as cost
    from {{ source('quote', 'quote') }}
)
select gold.*, source.*
from gold, source
where gold.n <> source.n
   or gold.net is distinct from source.net
   or gold.vat is distinct from source.vat
   or gold.gross is distinct from source.gross
   or gold.cost is distinct from source.cost
