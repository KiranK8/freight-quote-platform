{#- Generic test: the pair of columns a, b is unique (no dbt_utils package needed). -#}
{% test unique_pair(model, a, b) %}
select {{ a }}, {{ b }}, count(*) as n
from {{ model }}
group by {{ a }}, {{ b }}
having count(*) > 1
{% endtest %}
