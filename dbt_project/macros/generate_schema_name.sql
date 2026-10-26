{#
    Put models and seeds exactly into the schema they name (e.g. ref).

    dbt's default joins the profile schema and the custom schema with an underscore,
    so a seed with schema "ref" would land in "silver_ref". This project uses fixed
    schema names (bronze, silver, ref, gold), so the custom schema is used as it is.
    Without a custom schema, the profile schema (silver) is used.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
