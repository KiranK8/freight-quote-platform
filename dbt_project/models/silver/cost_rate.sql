-- Purchase prices of the subcontractors, one table for both kinds:
--   GROUPAGE: per zone and weight bracket (from, to], EUR per shipment or per 100 kg
--   FTL:      per vehicle and distance band (from, to], EUR per road km
-- Validity: the cost sheet text "gültig vom A bis B" (groupage) or the columns
-- "gültig ab" / "gültig bis" (FTL; end day included -> + 1 day).
-- Re-delivery (decision 92): per kind and validity start the newest file version
-- containing it.

with grid as (
    select r.*, e.number_locale, e.logical_key, e.file_version
    from {{ source('bronze', 'extracted_cost_rate') }} as r
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

ftl as (
    select r.*, e.number_locale, e.logical_key, e.file_version
    from {{ source('bronze', 'extracted_ftl_cost') }} as r
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

groupage_typed as (
    select
        'GROUPAGE' as service_type,
        btrim(g.sub_id_text) as sub_id,
        {{ validity_from('g.validity_text') }} as valid_from,
        {{ validity_to('g.validity_text') }} as valid_to,
        (regexp_match(g.zone_text, '(\d+)'))[1]::int as zone,
        {{ parse_weight_range('g.bracket_text', 'from') }} as kg_from,
        {{ parse_weight_range('g.bracket_text', 'to') }} as kg_to,
        null::text as vehicle,
        null::int as km_from,
        null::int as km_to,
        case
            when g.unit_text ~* 'sendung|pauschal' then 'PER_SHIPMENT'
            when g.unit_text ~* '100\s*kg' then 'PER_100KG'
        end as unit,
        {{ extracted_number('g', 'cost_text', 'cost', 'g.number_locale') }} as cost,
        g.sheet, g.source_ref, g.refs, g.confidence, g.logical_key, g.file_version,
        g.source_file, g.load_id
    from grid as g
),

ftl_typed as (
    select
        'FTL' as service_type,
        null::text as sub_id,
        {{ parse_date_de('f.valid_from_text') }} as valid_from,
        {{ convert_end_inclusive(parse_date_de('f.valid_to_text')) }} as valid_to,
        null::int as zone,
        null::int as kg_from,
        null::int as kg_to,
        btrim(f.vehicle_text) as vehicle,
        {{ parse_km_range('f.km_band_text', 'from') }} as km_from,
        {{ parse_km_range('f.km_band_text', 'to') }} as km_to,
        'PER_KM' as unit,
        {{ extracted_number('f', 'cost_text', 'cost', 'f.number_locale') }} as cost,
        f.sheet, f.source_ref, f.refs, f.confidence, f.logical_key, f.file_version,
        f.source_file, f.load_id
    from ftl as f
),

combined as (
    select * from groupage_typed
    union all
    select * from ftl_typed
),

current_periods as (
    {{ newest_version_per_period('combined', ['service_type', 'valid_from']) }}
),

checked as (
    select
        c.*,
        {{ reasons([
            "case when c.valid_from is null or c.valid_to is null then 'VALIDITY_MISSING' end",
            "case when c.cost is null or c.cost < 0 then 'COST_UNREADABLE' end",
            "case when c.unit is null then 'UNIT_UNKNOWN' end",
            "case when c.service_type = 'GROUPAGE' and (c.zone is null or c.kg_to is null) then 'BRACKET_UNREADABLE' end",
            "case when c.service_type = 'FTL' and c.km_from is null then 'KM_BAND_UNREADABLE' end",
        ]) }} as dq_errors,
        array[]::text[] as dq_warnings
    from current_periods as c
)

select
    *,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
