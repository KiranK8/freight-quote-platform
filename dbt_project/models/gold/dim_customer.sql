-- Customers as a slowly changing dimension type 2, from the customer snapshot (via
-- ref.customer): one row per customer and version, valid_from / valid_to. Facts pick the
-- version valid at their event time. Only what reporting needs: number, name, group,
-- city, status - no contact person, e-mail, phone or street.
-- customer_key -1 = no customer (guest requests) or unknown.

with versions as (
    select
        customer_no,
        name,
        customer_group,
        left(plz, 2)                                  as plz2,
        city,
        status,
        valid_from,
        valid_to,
        is_current
    from {{ ref('ref_customer') }}
)

select
    row_number() over (order by customer_no, valid_from)::int  as customer_key,
    customer_no,
    name                                                       as customer_name,
    customer_group,
    plz2,
    city,
    status,
    valid_from,
    valid_to,
    is_current
from versions

union all

select -1, null, 'Gast / unbekannt', 'GUEST', null, null, null,
       timestamptz '1900-01-01', null, true
