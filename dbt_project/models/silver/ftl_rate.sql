-- Full truck load rates: vehicle, distance band (km_from, km_to], EUR per road km and
-- minimum price, per price version (validity from the sheet text).
-- Re-delivery (decision 92): per validity start the newest file version containing it.

with x as (
    select r.*, e.number_locale, e.logical_key, e.file_version
    from {{ source('bronze', 'extracted_ftl_rate') }} as r
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

typed as (
    select
        {{ validity_from('x.validity_text') }} as valid_from,
        {{ validity_to('x.validity_text') }} as valid_to,
        btrim(x.vehicle_text) as vehicle,
        {{ parse_km_range('x.km_band_text', 'from') }} as km_from,
        {{ parse_km_range('x.km_band_text', 'to') }} as km_to,
        {{ extracted_number('x', 'price_text', 'price', 'x.number_locale') }} as price_per_km,
        {{ extracted_number('x', 'min_price_text', 'min_price', 'x.number_locale') }} as min_price,
        x.km_band_text,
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
        {{ reasons([
            "case when t.valid_from is null or t.valid_to is null then 'VALIDITY_MISSING' end",
            "case when t.km_from is null then 'KM_BAND_UNREADABLE' end",
            "case when t.price_per_km is null or t.price_per_km <= 0 then 'PRICE_UNREADABLE' end",
        ]) }} as dq_errors,
        {{ reasons(["case when t.min_price is null then 'MINIMUM_PRICE_MISSING' end"]) }} as dq_warnings
    from current_periods as t
)

select
    *,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
