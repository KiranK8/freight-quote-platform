-- Monthly diesel price (latest file version): "2026-10;1,620" -> month 2026-10-01, 1.620.

with raw as (
    select r.*, f.number_locale, f.logical_key, f.file_version
    from {{ source('bronze', 'raw_diesel_index') }} as r
    join {{ ref('file_version') }} as f on f.load_id = r.load_id and f.is_latest
),

typed as (
    select
        case when btrim(period) ~ '^\d{4}-\d{2}$'
             then {{ safe_make_date("substr(btrim(period), 1, 4)::int", "substr(btrim(period), 6, 2)::int", "1") }}
        end as month,
        {{ parse_number('price', 'number_locale') }} as price_eur_per_l,
        btrim(unit) as unit,
        btrim(source_url) as source_note,
        period as period_text,
        price as price_text,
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
            "case when t.month is null then 'PERIOD_UNREADABLE' end",
            "case when t.price_eur_per_l is null then 'PRICE_UNREADABLE' end",
            "case when t.price_eur_per_l not between 0.5 and 5 then 'PRICE_IMPLAUSIBLE' end",
            "case when count(*) over (partition by t.month) > 1 then 'MONTH_DUPLICATE' end",
        ]) }} as dq_errors,
        {{ reasons(["case when t.unit is distinct from 'EUR/l' then 'UNIT_NOT_EUR_PER_L' end"]) }} as dq_warnings
    from typed as t
)

select
    *,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
