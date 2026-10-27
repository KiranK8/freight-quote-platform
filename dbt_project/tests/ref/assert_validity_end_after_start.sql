-- Validity convention [valid_from, valid_to): valid_to is after valid_from everywhere.

{% set tables = ['ref_customer_contract', 'ref_tariff', 'ref_ftl_rate', 'ref_part_load_rate',
                 'ref_surcharge_rule', 'ref_toll_rate', 'ref_cost_rate', 'ref_cost_extra'] %}
{% for t in tables %}
select '{{ t }}' as model, valid_from, valid_to
from {{ ref(t) }}
where valid_to is not null and valid_to <= valid_from
{% if not loop.last %}union all{% endif %}
{% endfor %}
