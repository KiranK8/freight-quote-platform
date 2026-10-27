-- Diesel floater bands (latest file version): diesel price from (included) to (excluded)
-- -> surcharge percent. Bands must touch exactly (no gap, no overlap).

with raw as (
    select r.*, f.number_locale, f.logical_key, f.file_version
    from {{ source('bronze', 'raw_diesel_floater_band') }} as r
    join {{ ref('file_version') }} as f on f.load_id = r.load_id and f.is_latest
),

typed as (
    select
        {{ parse_number('price_from', 'number_locale') }} as price_from,
        {{ parse_number('price_to', 'number_locale') }} as price_to,
        {{ parse_number('surcharge_pct', 'number_locale') }} as surcharge_pct,
        logical_key,
        file_version,
        source_file,
        row_number as source_row,
        load_id
    from raw
),

checked as (
    select
        t.*,
        {{ reasons([
            "case when t.price_from is null or t.price_to is null or t.surcharge_pct is null then 'VALUE_UNREADABLE' end",
            "case when t.price_to <= t.price_from then 'BAND_END_BEFORE_START' end",
            "case when t.surcharge_pct not between 0 and 100 then 'PERCENT_OUT_OF_RANGE' end",
            "case when lead(t.price_from) over (order by t.price_from) < t.price_to then 'BAND_OVERLAP' end",
        ]) }} as dq_errors,
        {{ reasons([
            "case when lead(t.price_from) over (order by t.price_from) > t.price_to then 'BAND_GAP' end",
        ]) }} as dq_warnings
    from typed as t
)

select
    *,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
