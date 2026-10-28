-- Extra costs of the subcontractors (Avis, tail lift, pallet exchange, ...). The sheet
-- names only a year; the year means the cost version of the same file that starts in that
-- year, else the one that ends in that year (the groupage cost sheets give the exact
-- validity, e.g. "Jahr 2024" -> 2024-11-01 to 2026-01-01; decision 65). A tail lift cost
-- "je Stopp" applies to pickup and delivery. Re-delivery (decision 92): the cost versions
-- of every file version are read from bronze (a superseded version still knows its
-- periods), then per validity start the newest file version containing it wins.

with x as (
    select r.*, e.number_locale, e.logical_key, e.file_version
    from {{ source('bronze', 'extracted_cost_extra') }} as r
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

cost_versions as (
    select distinct
        r.load_id,
        {{ validity_from('r.validity_text') }} as valid_from,
        {{ validity_to('r.validity_text') }} as valid_to
    from {{ source('bronze', 'extracted_cost_rate') }} as r
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

versions as (
    select load_id, valid_from, valid_to,
           extract(year from valid_from)::int as start_year,
           extract(year from valid_to - 1)::int as end_year
    from cost_versions
    where valid_from is not null
),

typed as (
    select
        x.*,
        (regexp_match(x.year_text, '(\d{4})'))[1]::int as year,
        coalesce(a1.charge_code, a2.charge_code) as base_code,
        {{ extracted_number('x', 'value_text', 'value', 'x.number_locale') }} as value
    from x
    left join {{ ref('charge_alias') }} as a1 on a1.normalized_name = lower(btrim(x.name_text))
    left join {{ ref('charge_alias') }} as a2
        on a2.normalized_name = lower(btrim(x.name_text)) || 'zuschlag'
),

expanded as (
    select
        t.*,
        c.charge_code,
        coalesce(vs.valid_from, ve.valid_from) as valid_from,
        coalesce(vs.valid_to, ve.valid_to) as valid_to
    from typed as t
    left join versions as vs on vs.load_id = t.load_id and vs.start_year = t.year
    left join versions as ve on ve.load_id = t.load_id and ve.end_year = t.year
    cross join lateral (
        select unnest(case when t.unit_text ~* 'stopp' and t.base_code like 'TAIL_LIFT%'
                           then array['TAIL_LIFT_PICKUP', 'TAIL_LIFT_DELIVERY']
                           else array[t.base_code] end) as charge_code
    ) as c
),

current_periods as (
    {{ newest_version_per_period('expanded', ['valid_from']) }}
)

select
    charge_code,
    valid_from,
    valid_to,
    case
        when unit_text ~ '%' then 'PERCENT_OF_GOODS_VALUE'
        when unit_text ~* '100\s*kg' then 'PER_100KG'
        when unit_text ~* 'palette' then 'PER_UNIT'
        else 'PER_SHIPMENT'
    end as calc_method,
    value,
    unit_text,
    name_text as name_de,
    year,
    sheet,
    source_ref,
    refs,
    confidence,
    logical_key,
    file_version,
    source_file,
    load_id,
    {{ dq_status(
        reasons([
            "case when charge_code is null then 'CHARGE_NAME_UNKNOWN' end",
            "case when value is null then 'VALUE_UNREADABLE' end",
            "case when valid_from is null then 'VERSION_YEAR_UNKNOWN' end",
        ]),
        "array[]::text[]"
    ) }} as dq_status,
    {{ reasons([
        "case when charge_code is null then 'CHARGE_NAME_UNKNOWN' end",
        "case when value is null then 'VALUE_UNREADABLE' end",
        "case when valid_from is null then 'VERSION_YEAR_UNKNOWN' end",
    ]) }} as dq_reasons
from current_periods
