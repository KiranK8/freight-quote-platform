{#
  Lookups of the gold facts (phase 12).

  customer_key_join(customer_no, at): LEFT JOIN LATERAL giving "ck.customer_key", the
  version of dim_customer valid at the event time; an event before the first known
  version (shipment history older than the snapshot) gets the oldest version; no
  customer (guests) -> no row, the fact uses coalesce(ck.customer_key, -1).

  local_date_key(ts): the Berlin calendar day of a timestamp as YYYYMMDD (dim_date).
#}

{% macro customer_key_join(customer_no, at) -%}
left join lateral (
    select c.customer_key
    from {{ ref('dim_customer') }} as c
    where c.customer_no = {{ customer_no }}
    order by ({{ at }} >= c.valid_from and (c.valid_to is null or {{ at }} < c.valid_to)) desc,
             c.valid_from
    limit 1
) as ck on true
{%- endmacro %}

{% macro local_date_key(ts) -%}
coalesce(to_char(({{ ts }}) at time zone 'Europe/Berlin', 'YYYYMMDD')::int, -1)
{%- endmacro %}
