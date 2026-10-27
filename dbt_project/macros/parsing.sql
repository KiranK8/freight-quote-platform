{#
  Parsing macros: turn text from the source files into typed values.
  Rule: a value that does not have one of the known formats becomes NULL (and the model
  flags it); nothing is guessed, and no value can make the build fail.
  Number locale is declared per source (config/sources.yaml, ops.load_log.number_locale):
    de  = German: "1.500,50" -> 1500.50, "1.500" -> 1500, "15,80" -> 15.80
    iso = "1500.50"
  Tested by tests/macros/*.sql.
#}

{% macro parse_german_decimal(expr) -%}
(case
    when btrim({{ expr }}) ~ '^-?\d{1,3}(\.\d{3})+(,\d+)?$'
      or btrim({{ expr }}) ~ '^-?\d+(,\d+)?$'
    then replace(replace(btrim({{ expr }}), '.', ''), ',', '.')::numeric
end)
{%- endmacro %}


{% macro parse_iso_decimal(expr) -%}
(case when btrim({{ expr }}) ~ '^-?\d+(\.\d+)?$' then btrim({{ expr }})::numeric end)
{%- endmacro %}


{# A number written in the file's locale. #}
{% macro parse_number(expr, locale) -%}
(case when {{ locale }} = 'de' then {{ parse_german_decimal(expr) }}
      else {{ parse_iso_decimal(expr) }} end)
{%- endmacro %}


{# An Excel cell: numbers are stored with a dot (value_type n); text cells are written
   in the file's locale (e.g. "15,02" in a German price list). #}
{% macro parse_cell_number(expr, value_type, locale) -%}
(case when {{ value_type }} = 'n' then {{ parse_iso_decimal(expr) }}
      else {{ parse_number(expr, locale) }} end)
{%- endmacro %}


{# A percentage as written: "9,5 %", "5,5 Prozent", "8 v.H.", "8", "kein" (= 0). #}
{% macro parse_percent(expr) -%}
(case
    when {{ expr }} ~* '^\s*kein' then 0::numeric
    else {{ parse_german_decimal("(regexp_match(" ~ expr ~ ", '(-?\d+(?:,\d+)?)'))[1]") }}
end)
{%- endmacro %}


{# make_date that returns NULL for impossible dates (31.02.) instead of failing. #}
{% macro safe_make_date(y, m, d) -%}
(case when ({{ m }}) between 1 and 12 then
    case when ({{ d }}) between 1 and extract(
        day from (make_date(({{ y }}), ({{ m }}), 1) + interval '1 month' - interval '1 day'))::int
    then make_date(({{ y }}), ({{ m }}), ({{ d }})) end
end)
{%- endmacro %}


{% macro german_month(expr) -%}
(case lower(btrim({{ expr }}))
    when 'januar' then 1 when 'februar' then 2 when 'märz' then 3 when 'maerz' then 3
    when 'april' then 4 when 'mai' then 5 when 'juni' then 6 when 'juli' then 7
    when 'august' then 8 when 'september' then 9 when 'oktober' then 10
    when 'november' then 11 when 'dezember' then 12
end)
{%- endmacro %}


{# A date as written in German sources, day always first:
   dd.mm.yyyy, d.m.yy (20yy), ISO yyyy-mm-dd, yyyymmdd (old system), Excel day number
   (base 1899-12-30, e.g. 45658 = 2025-01-01) and "1. Januar 2026". #}
{% macro parse_date_de(expr) -%}
{%- set t = "btrim(" ~ expr ~ ")" -%}
(case
    when {{ t }} ~ '^\d{1,2}\.\d{1,2}\.\d{4}$' then {{ safe_make_date(
        "split_part(" ~ t ~ ", '.', 3)::int", "split_part(" ~ t ~ ", '.', 2)::int",
        "split_part(" ~ t ~ ", '.', 1)::int") }}
    when {{ t }} ~ '^\d{1,2}\.\d{1,2}\.\d{2}$' then {{ safe_make_date(
        "2000 + split_part(" ~ t ~ ", '.', 3)::int", "split_part(" ~ t ~ ", '.', 2)::int",
        "split_part(" ~ t ~ ", '.', 1)::int") }}
    when {{ t }} ~ '^\d{4}-\d{2}-\d{2}$' then {{ safe_make_date(
        "substr(" ~ t ~ ", 1, 4)::int", "substr(" ~ t ~ ", 6, 2)::int",
        "substr(" ~ t ~ ", 9, 2)::int") }}
    when {{ t }} ~ '^\d{8}$' then {{ safe_make_date(
        "substr(" ~ t ~ ", 1, 4)::int", "substr(" ~ t ~ ", 5, 2)::int",
        "substr(" ~ t ~ ", 7, 2)::int") }}
    when {{ t }} ~ '^\d{5}$' and {{ t }}::int between 20000 and 80000
        then date '1899-12-30' + {{ t }}::int
    when {{ t }} ~* '^\d{1,2}\.\s*[a-zäöü]+\s+\d{4}$' then {{ safe_make_date(
        "(regexp_match(" ~ t ~ ", '(\d{4})$'))[1]::int",
        german_month("(regexp_match(" ~ t ~ ", '\.\s*([A-Za-zäöüÄÖÜ]+)\s'))[1]"),
        "(regexp_match(" ~ t ~ ", '^(\d{1,2})'))[1]::int") }}
end)
{%- endmacro %}


{# The source says the last valid day ("bis 31.12.2026"); the platform stores the first
   day that is no longer valid (2027-01-01): periods are [valid_from, valid_to). #}
{% macro convert_end_inclusive(date_expr) -%}
(({{ date_expr }}) + 1)
{%- endmacro %}


{# Validity texts: "gültig vom 01.01.2026 bis 31.12.2026", "Tabelle B – gültig ab 01.12.2025". #}
{% macro validity_from(expr) -%}
{{ parse_date_de("(regexp_match(" ~ expr ~ ", '(\d{1,2}\.\d{1,2}\.\d{2,4})'))[1]") }}
{%- endmacro %}

{% macro validity_to(expr) -%}
{{ convert_end_inclusive(parse_date_de(
    "(regexp_match(" ~ expr ~ ", 'bis\s+(\d{1,2}\.\d{1,2}\.\d{2,4})'))[1]")) }}
{%- endmacro %}


{# Weight bracket "2001-2500", "2.001-2.500 kg", "bis 30 kg pauschal": brackets are
   (from, to] (decision 26), so the label 2001-2500 means from 2000 to 2500.
   "bis 30" has no lower bound in the label (NULL; the model takes the previous bracket's
   upper bound). part = 'from' or 'to'. #}
{% macro parse_weight_range(expr, part) -%}
{%- set t = "replace(" ~ expr ~ ", '.', '')" -%}
{%- if part == 'from' -%}
(case when {{ t }} ~ '^\s*\d+\s*-\s*\d+' then
    greatest((regexp_match({{ t }}, '^\s*(\d+)'))[1]::int - 1, 0) end)
{%- else -%}
(case
    when {{ t }} ~ '^\s*\d+\s*-\s*\d+' then (regexp_match({{ t }}, '^\s*\d+\s*-\s*(\d+)'))[1]::int
    when {{ t }} ~* '^\s*bis\s+\d+' then (regexp_match({{ t }}, '(\d+)'))[1]::int
end)
{%- endif -%}
{%- endmacro %}


{# Distance band "0-100 km", "101-250 km", "über 750 km": (from, to], open upper end. #}
{% macro parse_km_range(expr, part) -%}
{%- set t = "replace(" ~ expr ~ ", '.', '')" -%}
{%- if part == 'from' -%}
(case
    when {{ t }} ~ '^\s*\d+\s*-\s*\d+' then
        greatest((regexp_match({{ t }}, '^\s*(\d+)'))[1]::int - 1, 0)
    when {{ t }} ~* '^\s*(über|ueber|ab|>)\s*\d+' then (regexp_match({{ t }}, '(\d+)'))[1]::int
end)
{%- else -%}
(case when {{ t }} ~ '^\s*\d+\s*-\s*\d+' then (regexp_match({{ t }}, '-\s*(\d+)'))[1]::int end)
{%- endif -%}
{%- endmacro %}


{# Postcode: country prefix "D-" removed, a lost leading zero restored ("1067" -> "01067").
   Anything else is returned unchanged (and flagged by the model). #}
{% macro normalize_plz(expr) -%}
{%- set t = "regexp_replace(btrim(" ~ expr ~ "), '^(D|DE)\s*-\s*', '', 'i')" -%}
(case when {{ t }} ~ '^\d{4}$' then '0' || {{ t }} else {{ t }} end)
{%- endmacro %}

{# Which correction normalize_plz made (NULL = none). #}
{% macro plz_fix_reason(expr) -%}
(case
    when btrim({{ expr }}) ~* '^(D|DE)\s*-\s*\d{4,5}$' then 'PLZ_COUNTRY_PREFIX_REMOVED'
    when btrim({{ expr }}) ~ '^\d{4}$' then 'PLZ_LEADING_ZERO_ADDED'
end)
{%- endmacro %}


{# Company name for matching: lower case, umlauts written out (ä -> ae, ß -> ss), legal
   form (GmbH, G.m.b.H., GmbH & Co. KG, AG, KG, e.K.) and punctuation removed. #}
{% macro normalize_name(expr) -%}
btrim(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
    replace(replace(replace(replace(lower(btrim({{ expr }})), 'ä', 'ae'), 'ö', 'oe'), 'ü', 'ue'), 'ß', 'ss'),
    'g\.\s*m\.\s*b\.\s*h\.?', 'gmbh', 'g'),
    'e\.\s*k\.?', 'ek', 'g'),
    '[^a-z0-9]+', ' ', 'g'),
    '\m(gmbh|co|kg|ag|ek)\M', ' ', 'g'),
    '\s+', ' ', 'g'))
{%- endmacro %}


{# Text code -> platform code through the seed code_alias (domain: SERVICE_TYPE, ...). #}
{% macro code_lookup(domain, expr) -%}
(select a.code from {{ ref('code_alias') }} as a
 where a.domain = '{{ domain }}' and a.normalized_name = lower(btrim({{ expr }})))
{%- endmacro %}


{# dq_status from the arrays of error and warning reasons (empty arrays: OK). #}
{% macro dq_status(errors, warnings) -%}
(case
    when cardinality({{ errors }}) > 0 then 'ERROR'
    when cardinality({{ warnings }}) > 0 then 'WARN'
    else 'OK'
end)
{%- endmacro %}

{# array of the non-null reason codes #}
{% macro reasons(items) -%}
array_remove(array[{{ items | join(', ') }}]::text[], null)
{%- endmacro %}


{# Road km between two coordinates (phase 4 rule): haversine x DETOUR_FACTOR, rounded
   half-up to whole km, at least MIN_DISTANCE_KM. Same as pricing_engine/geo.py. #}
{% macro road_km(lat1, lon1, lat2, lon2, detour, min_km) -%}
greatest(round(round((2 * 6371.0088 * asin(sqrt(
    power(sin(radians(({{ lat2 }})::float8 - ({{ lat1 }})::float8) / 2), 2)
    + cos(radians(({{ lat1 }})::float8)) * cos(radians(({{ lat2 }})::float8))
      * power(sin(radians(({{ lon2 }})::float8 - ({{ lon1 }})::float8) / 2), 2)
)))::numeric, 3) * ({{ detour }}), 0), round({{ min_km }}, 0))::int
{%- endmacro %}


{# A value located by an extractor in an Excel cell: its type comes from the cell itself
   (lineage: load_id, sheet and the cell address stored in refs). Numbers stored by Excel
   are read as such, text cells in the file's number locale. #}
{% macro extracted_number(alias, text_column, ref_key, locale) -%}
{{ parse_cell_number(
    alias ~ "." ~ text_column,
    "(select c.value_type from " ~ source('bronze', 'raw_excel_cell') ~ " as c where c.load_id = "
        ~ alias ~ ".load_id and c.sheet = " ~ alias ~ ".sheet and c.cell_ref = " ~ alias
        ~ ".refs ->> '" ~ ref_key ~ "')",
    locale) }}
{%- endmacro %}
