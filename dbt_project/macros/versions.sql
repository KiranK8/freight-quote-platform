{% macro newest_version_per_period(relation, period_columns) %}
{#- Re-delivery rule (decision 92): rows of `relation` (columns logical_key, file_version and
    the period columns) from the newest file version that contains the period. A newer
    version replaces only the periods it contains; periods found only in older versions
    stay. A period is the validity start, plus further key columns where one file holds
    several tables with their own validity (e.g. service_type). -#}
select r.*
from {{ relation }} as r
where r.file_version = (
    select max(o.file_version)
    from {{ relation }} as o
    where o.logical_key = r.logical_key
    {%- for column in period_columns %}
      and o.{{ column }} is not distinct from r.{{ column }}
    {%- endfor %}
)
{% endmacro %}
