{#
  A place name for searching: lower case, "-" and "/" as spaces, brackets removed, single
  spaces. variant 'ae': ä->ae, ö->oe, ü->ue (German spelling without umlauts); variant 'a':
  ä->a, ö->o, ü->u (typed without the dots). Both: ß->ss. The API normalises the typed
  text the same way (quote_api/services/locations.py, normalize); a test compares both.
#}
{% macro normalize_place(expr, variant) -%}
    {%- if variant == 'ae' -%}
        {%- set umlauts = "replace(replace(replace(lower(" ~ expr ~ "), 'ä', 'ae'), 'ö', 'oe'), 'ü', 'ue')" -%}
    {%- else -%}
        {%- set umlauts = "translate(lower(" ~ expr ~ "), 'äöü', 'aou')" -%}
    {%- endif -%}
    trim(regexp_replace(translate(replace({{ umlauts }}, 'ß', 'ss'), '-/()', '  '), '\s+', ' ', 'g'))
{%- endmacro %}
