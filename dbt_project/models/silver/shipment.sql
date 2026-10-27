-- One row per row of the shipment files (latest version of each month), old and new
-- layout together: typed, codes mapped, customer matched, checked.
-- Repairs with a certain rule are WARN: lost leading zero / country prefix in a postcode,
-- an Excel day number as date, missing loading metres (recalculated from pallets and
-- packaging). A shipment number already seen in an earlier file is a DUPLICATE_SHIPMENT:
-- kept, but not counted (is_counted = false). ERROR: unreadable date, unknown postcode,
-- customer not (yet) matched, unknown service, weight 0 or implausible.

with raw as (
    select r.*, f.source_name, f.logical_key, f.file_version, f.number_locale
    from {{ source('bronze', 'raw_shipment_history') }} as r
    join {{ ref('file_version') }} as f on f.load_id = r.load_id and f.is_latest
),

typed as (
    select
        r.source_name,
        r.logical_key,
        r.file_version,
        r.load_id,
        r.source_file,
        r.row_number,
        btrim(r.shipment_no) as shipment_no,
        r.ship_date as ship_date_text,
        {{ parse_date_de('r.ship_date') }} as ship_date,
        btrim(r.ship_date) ~ '^\d{5}$' as date_from_excel_serial,
        btrim(r.customer) as customer_raw,
        r.from_plz as from_plz_raw,
        {{ normalize_plz('r.from_plz') }} as from_plz,
        {{ plz_fix_reason('r.from_plz') }} as from_plz_fix,
        r.to_plz as to_plz_raw,
        {{ normalize_plz('r.to_plz') }} as to_plz,
        {{ plz_fix_reason('r.to_plz') }} as to_plz_fix,
        r.service as service_raw,
        {{ code_lookup('SERVICE_TYPE', 'r.service') }} as service_type,
        r.service_level as service_level_raw,
        {{ code_lookup('SERVICE_LEVEL', 'r.service_level') }} as service_level,
        r.packaging as packaging_raw,
        (select a.packaging_code from {{ ref('packaging_alias') }} as a
         where a.normalized_name = lower(btrim(r.packaging))) as packaging,
        {{ parse_number('r.pallets', 'r.number_locale') }}::int as pallets,
        {{ parse_number('r.kg', 'r.number_locale') }} as actual_kg,
        {{ parse_number('r.volume', 'r.number_locale') }} as volume_m3,
        {{ parse_number('r.ldm', 'r.number_locale') }} as ldm_stated,
        {{ parse_number('r.chargeable_kg', 'r.number_locale') }}::int as chargeable_kg,
        {{ parse_number('r.zone', 'r.number_locale') }}::int as zone,
        {{ parse_number('r.base_freight', 'r.number_locale') }} as base_freight,
        abs({{ parse_number('r.discount', 'r.number_locale') }}) as discount,
        {{ parse_number('r.diesel', 'r.number_locale') }} as diesel,
        {{ parse_number('r.toll', 'r.number_locale') }} as toll,
        nullif(btrim(r.extras), '') as extras_text,
        {{ parse_number('r.insurance', 'r.number_locale') }} as insurance,
        {{ parse_number('r.net_total', 'r.number_locale') }} as net_total,
        {{ parse_number('r.cost', 'r.number_locale') }} as cost
    from raw as r
),

rules as (
    select
        d.ship_date,
        max(c.value) filter (where c.rule_code = 'LDM_DIVISOR') as ldm_divisor,
        max(c.value) filter (where c.rule_code = 'LDM_TO_KG') as ldm_to_kg,
        max(c.value) filter (where c.rule_code = 'STACKABLE_LDM_FACTOR') as stackable_factor,
        max(c.value) filter (where c.rule_code = 'TRUCK_MAX_KG') as truck_max_kg
    from (select distinct ship_date from typed where ship_date is not null) as d
    join {{ source('rules', 'conversion_rule') }} as c
        on c.valid_from <= d.ship_date and (c.valid_to is null or d.ship_date < c.valid_to)
    group by d.ship_date
),

enriched as (
    select
        t.*,
        m.customer_no,
        m.match_method,
        m.match_confidence,
        m.review_reason as customer_review_reason,
        fp.plz is not null as from_plz_known,
        tp.plz is not null as to_plz_known,
        pt.length_cm * pt.width_cm / 10000 / ru.ldm_divisor * t.pallets as ldm_full,
        ru.ldm_to_kg,
        ru.stackable_factor,
        ru.truck_max_kg,
        row_number() over (partition by t.shipment_no order by t.logical_key, t.row_number)
            as occurrence,
        first_value(t.source_file) over (
            partition by t.shipment_no order by t.logical_key, t.row_number) as first_source_file
    from typed as t
    left join {{ ref('customer_match') }} as m on m.raw_name = t.customer_raw
    left join {{ ref('postal_code') }} as fp on fp.plz = t.from_plz
    left join {{ ref('postal_code') }} as tp on tp.plz = t.to_plz
    left join {{ ref('packaging_type') }} as pt on pt.code = t.packaging and pt.counts_as_pallet
    left join rules as ru on ru.ship_date = t.ship_date
),

ldm as (
    select
        e.*,
        case
            when e.ldm_stated is not null then e.ldm_stated
            -- recalculated: full floor space, halved (stackable) if the chargeable weight
            -- shows the goods cannot have used the full floor space
            when e.ldm_full is not null and e.ldm_full * e.ldm_to_kg <= e.chargeable_kg
                then round(e.ldm_full, 2)
            when e.ldm_full is not null then round(e.ldm_full * e.stackable_factor, 2)
            when e.pallets = 0 then 0
        end as ldm
    from enriched as e
),

checked as (
    select
        l.*,
        {{ reasons([
            "case when l.ship_date is null then 'SHIP_DATE_UNREADABLE' end",
            "case when not l.from_plz_known then 'FROM_PLZ_UNKNOWN' end",
            "case when not l.to_plz_known then 'TO_PLZ_UNKNOWN' end",
            "case when l.customer_no is null then coalesce(l.customer_review_reason, 'CUSTOMER_UNMATCHED') end",
            "case when l.service_type is null then 'SERVICE_UNKNOWN' end",
            "case when l.actual_kg = 0 then 'WEIGHT_ZERO' end",
            "case when l.actual_kg > l.chargeable_kg or l.actual_kg > l.truck_max_kg or (l.pallets > 0 and l.actual_kg / l.pallets > 1000) or (l.pallets = 0 and l.volume_m3 > 0 and l.actual_kg / l.volume_m3 > 1000) then 'WEIGHT_IMPLAUSIBLE' end",
            "case when l.actual_kg is null or l.chargeable_kg is null then 'WEIGHT_UNREADABLE' end",
            "case when l.base_freight is null or l.net_total is null then 'AMOUNT_UNREADABLE' end",
        ]) }} as dq_errors,
        {{ reasons([
            "case when l.date_from_excel_serial then 'DATE_EXCEL_SERIAL_CONVERTED' end",
            "case when l.from_plz_fix is not null then 'FROM_' || l.from_plz_fix end",
            "case when l.to_plz_fix is not null then 'TO_' || l.to_plz_fix end",
            "case when l.ldm_stated is null and l.ldm is not null then 'LDM_RECALCULATED' end",
            "case when l.occurrence > 1 then 'DUPLICATE_SHIPMENT' end",
            "case when l.packaging is null then 'PACKAGING_UNKNOWN' end",
            "case when l.service_level is null then 'SERVICE_LEVEL_UNKNOWN' end",
        ]) }} as dq_warnings
    from ldm as l
)

select
    shipment_no,
    ship_date,
    customer_no,
    customer_raw,
    match_method,
    match_confidence,
    from_plz,
    to_plz,
    service_type,
    service_level,
    packaging,
    pallets,
    actual_kg,
    volume_m3,
    ldm,
    ldm_stated,
    chargeable_kg,
    zone,
    base_freight,
    discount,
    base_freight - discount as net_freight,
    diesel,
    toll,
    extras_text,
    insurance,
    net_total,
    cost,
    occurrence > 1 as is_duplicate,
    occurrence = 1 as is_counted,
    case when occurrence > 1 then first_source_file end as duplicate_of_file,
    ship_date_text,
    from_plz_raw,
    to_plz_raw,
    service_raw,
    service_level_raw,
    packaging_raw,
    source_name,
    logical_key,
    file_version,
    source_file,
    row_number as source_row,
    load_id,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
