-- Toll rates from the toll table (PDF): weight class, axles, emission and CO2 class,
-- cent per km. Validity: from the "Gültig ab" sentence; the table names its year in the
-- title ("Mautsätze 2026"), so it ends with that year (decision 66). Re-delivery
-- (decision 92): per validity start the newest file version containing it.

with x as (
    select r.*, e.number_locale, e.logical_key, e.file_version
    from {{ source('bronze', 'extracted_toll_rate') }} as r
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

typed as (
    select
        {{ validity_from('x.validity_text') }} as valid_from,
        (regexp_match(x.title_text, '(\d{4})'))[1]::int as title_year,
        btrim(x.weight_class_text) as weight_class,
        btrim(x.axles_text) as axles,
        btrim(x.emission_class_text) as emission_class,
        (regexp_match(x.co2_class_text, '(\d+)\s*$'))[1]::int as co2_class,
        {{ parse_number('x.ct_per_km_text', 'x.number_locale') }} as ct_per_km,
        x.title_text,
        x.validity_text,
        x.sheet,
        x.source_ref,
        x.refs,
        x.confidence,
        x.logical_key,
        x.file_version,
        x.source_file,
        x.load_id
    from x
),

current_periods as (
    {{ newest_version_per_period('typed', ['valid_from']) }}
),

checked as (
    select
        t.*,
        case when t.title_year >= extract(year from t.valid_from)
             then make_date(t.title_year + 1, 1, 1) end as valid_to,
        {{ reasons([
            "case when t.valid_from is null then 'VALIDITY_MISSING' end",
            "case when t.co2_class is null then 'CO2_CLASS_UNREADABLE' end",
            "case when t.ct_per_km is null or t.ct_per_km < 0 then 'RATE_UNREADABLE' end",
        ]) }} as dq_errors,
        {{ reasons(["case when t.title_year is null then 'VALIDITY_END_FROM_TITLE_MISSING' end"]) }} as dq_warnings
    from current_periods as t
)

select
    *,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
