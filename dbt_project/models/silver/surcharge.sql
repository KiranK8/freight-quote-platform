-- Surcharge catalogue rows with charge code and calculation method, per price version.
-- The name is mapped with the seed charge_alias (also without a bracket part, e.g.
-- "Gefahrgutzuschlag (ADR)"). One catalogue row "Hebebühne ... je Abholung oder Zustellung"
-- stands for two charges (TAIL_LIFT_PICKUP and TAIL_LIFT_DELIVERY).
-- calc_method: PERCENT_OF_BASE (% of the net freight), PERCENT_OF_GOODS_VALUE,
-- PER_SHIPMENT, PER_UNIT (per pallet), PER_KM, PER_100KG, PER_HOUR (per started hour).
-- Re-delivery (decision 92): per validity start the newest file version containing it.

with x as (
    select r.*, e.number_locale, e.logical_key, e.file_version
    from {{ source('bronze', 'extracted_surcharge') }} as r
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

typed as (
    select
        x.*,
        {{ validity_from('x.validity_text') }} as valid_from,
        {{ validity_to('x.validity_text') }} as valid_to,
        {{ extracted_number('x', 'value_text', 'value', 'x.number_locale') }} as value,
        {{ extracted_number('x', 'minimum_text', 'minimum', 'x.number_locale') }} as min_amount,
        coalesce(a1.charge_code, a2.charge_code) as base_code
    from x
    left join {{ ref('charge_alias') }} as a1 on a1.normalized_name = lower(btrim(x.name_text))
    left join {{ ref('charge_alias') }} as a2
        on a2.normalized_name = lower(btrim(regexp_replace(x.name_text, '\s*\([^)]*\)', '', 'g')))
),

current_periods as (
    {{ newest_version_per_period('typed', ['valid_from']) }}
),

expanded as (
    select
        t.*,
        c.charge_code,
        c.stop
    from current_periods as t
    cross join lateral (
        select * from (values
            ('TAIL_LIFT_PICKUP', 'PICKUP'),
            ('TAIL_LIFT_DELIVERY', 'DELIVERY')
        ) as v (charge_code, stop)
        where coalesce(t.unit_text, '') || ' ' || coalesce(t.condition_text, '') ~* 'abholung oder zustellung'
        union all
        select t.base_code, null
        where not (coalesce(t.unit_text, '') || ' ' || coalesce(t.condition_text, '') ~* 'abholung oder zustellung')
    ) as c
),

methods as (
    select
        e.*,
        case
            when e.unit_text ~ '%' and e.unit_text || ' ' || coalesce(e.basis_text, '') ~* 'warenwert'
                then 'PERCENT_OF_GOODS_VALUE'
            when e.unit_text ~ '%' then 'PERCENT_OF_BASE'
            when e.unit_text ~* 'stunde' then 'PER_HOUR'
            when e.unit_text ~* '100\s*kg' then 'PER_100KG'
            when e.unit_text ~* 'palette' then 'PER_UNIT'
            when e.unit_text ~* '\mkm\M' then 'PER_KM'
            when e.unit_text ~* 'sendung|abholung|zustellung' then 'PER_SHIPMENT'
        end as calc_method
    from expanded as e
)

select
    charge_code,
    valid_from,
    valid_to,
    name_text as name_de,
    calc_method,
    value,
    min_amount,
    null::numeric as max_amount,
    jsonb_strip_nulls(jsonb_build_object(
        'basis', case
            when calc_method = 'PERCENT_OF_BASE' and basis_text ~* 'netto' then 'NET_FREIGHT'
            when calc_method = 'PERCENT_OF_BASE' and basis_text ~* 'grund' then 'BASE_FREIGHT'
        end,
        'unit', case when calc_method = 'PER_UNIT' then 'PALLET' end,
        'stop', stop,
        'per', case when calc_method = 'PER_HOUR' and unit_text ~* 'angefangen' then 'STARTED_HOUR' end,
        'free_minutes', (regexp_match(condition_text, '(\d+)\s+freien\s+Minuten', 'i'))[1]::int,
        'condition', condition_text
    )) as trigger,
    unit_text,
    basis_text,
    condition_text,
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
            "case when calc_method is null then 'CALC_METHOD_UNKNOWN' end",
            "case when value is null then 'VALUE_UNREADABLE' end",
            "case when valid_from is null or valid_to is null then 'VALIDITY_MISSING' end",
            "case when calc_method like 'PERCENT%' and value not between 0 and 100 then 'PERCENT_OUT_OF_RANGE' end",
        ]),
        "array[]::text[]"
    ) }} as dq_status,
    {{ reasons([
        "case when charge_code is null then 'CHARGE_NAME_UNKNOWN' end",
        "case when calc_method is null then 'CALC_METHOD_UNKNOWN' end",
        "case when value is null then 'VALUE_UNREADABLE' end",
        "case when valid_from is null or valid_to is null then 'VALIDITY_MISSING' end",
        "case when calc_method like 'PERCENT%' and value not between 0 and 100 then 'PERCENT_OUT_OF_RANGE' end",
    ]) }} as dq_reasons
from methods
