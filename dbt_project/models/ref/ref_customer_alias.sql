{{ config(alias='customer_alias') }}

-- Every spelling of a customer name the platform can resolve: the names in the customer
-- files (MASTER_FILE) and the names in shipment files and contracts matched automatically
-- or decided manually. Names still waiting for review are not here.

with names as (
    select k.name as alias, k.normalized_name, k.customer_no,
           'MASTER_FILE' as match_method, 1.000::numeric as match_confidence, 1 as priority
    from {{ ref('customer_known_name') }} as k
    union all
    select m.raw_name, m.normalized_name, m.customer_no,
           m.match_method, m.match_confidence, 2
    from {{ ref('customer_match') }} as m
    where m.dq_status <> 'ERROR' and m.customer_no is not null
)

select distinct on (alias)
    alias::text                           as alias,
    normalized_name::text                 as normalized_name,
    customer_no::text                     as customer_no,
    match_method::text                    as match_method,
    match_confidence::numeric(4, 3)       as match_confidence
from names
order by alias, priority
