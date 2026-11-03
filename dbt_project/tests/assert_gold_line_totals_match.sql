-- The price lines in gold add up to the same amounts as quote.quote_line.
select g.total, s.total
from (select sum(amount_eur) as total, count(*) as n from {{ ref('fact_quote_line') }}) as g,
     (select sum(amount_eur) as total, count(*) as n from {{ source('quote', 'quote_line') }}) as s
where g.total is distinct from s.total or g.n <> s.n
