-- Counted shipments with the price measures the history needs and three price checks:
--   net base freight = base freight - discount
--   measure: net base per 100 kg chargeable (GROUPAGE, PART_LOAD) or per road km (FTL)
--   list measure (decision 90): the standard-list equivalent per 100 kg / per km, i.e.
--     net base / (1 - the shipment's discount share) = base freight before discount, x
--     standard list price / price of the list actually used, for the shipment's zone and
--     weight bracket on its ship date (factor 1 for part loads, full trucks and shipments
--     on the standard list; no value when either list has no price); the price history of
--     all customers (scope ALL) compares a new price's standard equivalent with it
--   road km and zone recalculated from the postcodes (phase 4 rules); zone compared with
--     the zone in the file (ZONE_MISMATCH)
--   list price: the price list valid on the ship date (the customer's contract names it,
--     else the standard list) for zone and weight (part load per ldm, FTL per km); a charged
--     base freight more than list_price_tolerance_pct away is PRICE_DEVIATION (an odd price)
--   history band (ref.history_weight_band valid on history_as_of)
-- dq_status: the worst of the shipment, its extras and these checks.

{% set as_of = "date '" ~ var('history_as_of') ~ "'" %}

with s as (
    select * from {{ ref('shipment') }} where is_counted
),

rules as (
    select
        d.ship_date,
        max(c.value) filter (where c.rule_code = 'DETOUR_FACTOR') as detour_factor,
        max(c.value) filter (where c.rule_code = 'MIN_DISTANCE_KM') as min_distance_km
    from (select distinct ship_date from s where ship_date is not null) as d
    join {{ source('rules', 'conversion_rule') }} as c
        on c.valid_from <= d.ship_date and (c.valid_to is null or d.ship_date < c.valid_to)
    group by d.ship_date
),

geo as (
    select
        s.shipment_no,
        fp.plz2 as from_plz2,
        tp.plz2 as to_plz2,
        {{ road_km('fp.lat', 'fp.lon', 'tp.lat', 'tp.lon', 'ru.detour_factor', 'ru.min_distance_km') }}
            as road_km,
        fc.plz2 is not null as from_in_catchment,
        tc.plz2 is not null as to_in_catchment
    from s
    join {{ ref('postal_code') }} as fp on fp.plz = s.from_plz
    join {{ ref('postal_code') }} as tp on tp.plz = s.to_plz
    left join rules as ru on ru.ship_date = s.ship_date
    left join {{ ref('depot_coverage') }} as fc on fc.plz2 = fp.plz2
    left join {{ ref('depot_coverage') }} as tc on tc.plz2 = tp.plz2
),

zoned as (
    select
        g.*,
        case
            when g.from_in_catchment and g.to_in_catchment then (
                select min(b.zone) from {{ source('rules', 'zone_band') }} as b
                where b.tariff_id = 'STANDARD' and b.valid_from <= s.ship_date
                  and (b.valid_to is null or s.ship_date < b.valid_to))
            when g.from_in_catchment or g.to_in_catchment then (
                select m.zone from {{ ref('tariff_zone_map') }} as m
                where m.tariff_id = 'STANDARD'
                  and (case when g.from_in_catchment then g.to_plz2 else g.from_plz2 end)
                      between m.plz2_from and m.plz2_to)
            else (
                select b.zone from {{ source('rules', 'zone_band') }} as b
                where b.tariff_id = 'STANDARD' and b.valid_from <= s.ship_date
                  and (b.valid_to is null or s.ship_date < b.valid_to)
                  and g.road_km > b.km_from and (b.km_to is null or g.road_km <= b.km_to))
        end as zone_calculated
    from geo as g
    join s using (shipment_no)
),

contracted as (
    select
        s.shipment_no,
        c.contract_id,
        coalesce(c.tariff_ref, 'STD') as tariff_ref
    from s
    left join {{ ref('contract') }} as c
        on c.customer_no = s.customer_no and c.dq_status <> 'ERROR'
       and c.valid_from <= s.ship_date and s.ship_date < c.valid_to
),

list_price as (
    select
        s.shipment_no,
        k.contract_id,
        k.tariff_ref,
        t.tariff_id,
        case
            when s.service_type = 'GROUPAGE' then greatest(
                case l.unit when 'PER_SHIPMENT' then l.price
                            else round(l.price * s.chargeable_kg / 100, 2) end,
                t.minimum_charge)
            when s.service_type = 'PART_LOAD' then (
                select round(p.price_per_ldm * s.ldm, 2)
                from {{ ref('part_load_rate') }} as p
                where p.dq_status <> 'ERROR' and p.valid_from <= s.ship_date and s.ship_date < p.valid_to
                  and z.road_km > p.km_from and (p.km_to is null or z.road_km <= p.km_to))
            when s.service_type = 'FTL' then (
                select greatest(round(f.price_per_km * z.road_km, 2), f.min_price)
                from {{ ref('ftl_rate') }} as f
                where f.dq_status <> 'ERROR' and f.vehicle = '40t'
                  and f.valid_from <= s.ship_date and s.ship_date < f.valid_to
                  and z.road_km > f.km_from and (f.km_to is null or z.road_km <= f.km_to))
        end as list_base_freight,
        case
            when s.service_type <> 'GROUPAGE' or k.tariff_ref = 'STD' then 1::numeric
            when l.price > 0 and ls.price is not null and l.unit = ls.unit
                then ls.price / l.price
        end as standard_factor
    from s
    join contracted as k using (shipment_no)
    left join zoned as z using (shipment_no)
    left join {{ ref('tariff') }} as t
        on s.service_type = 'GROUPAGE' and t.tariff_ref = k.tariff_ref and t.dq_status <> 'ERROR'
       and t.valid_from <= s.ship_date and s.ship_date < t.valid_to
    left join {{ ref('tariff_line') }} as l
        on l.tariff_id = t.tariff_id and l.zone = s.zone and l.dq_status <> 'ERROR'
       and s.chargeable_kg > l.kg_from and s.chargeable_kg <= l.kg_to
    left join {{ ref('tariff') }} as ts
        on s.service_type = 'GROUPAGE' and ts.tariff_ref = 'STD' and ts.dq_status <> 'ERROR'
       and ts.valid_from <= s.ship_date and s.ship_date < ts.valid_to
    left join {{ ref('tariff_line') }} as ls
        on ls.tariff_id = ts.tariff_id and ls.zone = s.zone and ls.dq_status <> 'ERROR'
       and s.chargeable_kg > ls.kg_from and s.chargeable_kg <= ls.kg_to
),

bands as (
    select b.*
    from {{ source('rules', 'history_weight_band') }} as b
    join {{ source('rules', 'history_rule') }} as h using (rule_id)
    where h.valid_from <= {{ as_of }} and (h.valid_to is null or {{ as_of }} < h.valid_to)
),

extra_issues as (
    select
        shipment_no,
        array_agg(distinct r) filter (where r is not null) as reasons,
        sum(amount) as extras_total
    from {{ ref('shipment_extra') }}
    left join lateral unnest(dq_reasons) as r on true
    group by shipment_no
),

measured as (
    select
        s.*,
        z.from_plz2,
        z.to_plz2,
        z.road_km,
        z.zone_calculated,
        lp.contract_id,
        lp.tariff_ref,
        lp.tariff_id,
        lp.list_base_freight,
        lp.standard_factor,
        case when lp.list_base_freight > 0
             then round((s.base_freight - lp.list_base_freight) / lp.list_base_freight * 100, 2)
        end as list_deviation_pct,
        case
            when s.service_type in ('GROUPAGE', 'PART_LOAD') and s.chargeable_kg > 0
                then round(s.net_freight * 100 / s.chargeable_kg, 2)
            when s.service_type = 'FTL' and z.road_km > 0
                then round(s.net_freight / z.road_km, 2)
        end as measure_value,
        case
            when s.service_type in ('GROUPAGE', 'PART_LOAD') and s.chargeable_kg > 0
                then round(s.base_freight * lp.standard_factor * 100 / s.chargeable_kg, 2)
            when s.service_type = 'FTL' and z.road_km > 0
                then round(s.base_freight * lp.standard_factor / z.road_km, 2)
        end as list_measure_value,
        case when s.service_type = 'FTL' then 'NET_BASE_PER_KM' else 'NET_BASE_PER_100KG' end
            as measure,
        s.service_type = 'GROUPAGE' and s.chargeable_kg <= 100 as is_per_shipment_price,
        (select b.band_code from bands as b
         where b.service_type = s.service_type
           and (case when b.measure = 'KG' then s.chargeable_kg::numeric else s.ldm end) > b.from_value
           and (b.to_value is null
                or (case when b.measure = 'KG' then s.chargeable_kg::numeric else s.ldm end) <= b.to_value)
        ) as band_code,
        x.extras_total,
        coalesce(x.reasons, array[]::text[]) as extra_reasons
    from s
    left join zoned as z using (shipment_no)
    left join list_price as lp using (shipment_no)
    left join extra_issues as x using (shipment_no)
),

checked as (
    select
        m.*,
        {{ reasons([
            "case when m.list_base_freight is null then 'LIST_PRICE_MISSING' end",
            "case when abs(m.list_deviation_pct) > " ~ var('list_price_tolerance_pct') ~ " then 'PRICE_DEVIATION' end",
            "case when m.zone_calculated is distinct from m.zone and m.service_type = 'GROUPAGE' then 'ZONE_MISMATCH' end",
            "case when 'CHARGE_UNKNOWN' = any(m.extra_reasons) then 'EXTRA_CHARGE_UNKNOWN' end",
            "case when 'NEGATIVE_AMOUNT_SIGN_CORRECTED' = any(m.extra_reasons) then 'EXTRA_SIGN_CORRECTED' end",
            "case when 'EXTRA_UNREADABLE' = any(m.extra_reasons) then 'EXTRA_UNREADABLE' end",
        ]) }} as price_reasons
    from measured as m
)

select
    shipment_no,
    ship_date,
    customer_no,
    from_plz,
    to_plz,
    from_plz2,
    to_plz2,
    service_type,
    service_level,
    chargeable_kg,
    ldm,
    zone,
    zone_calculated,
    road_km,
    contract_id,
    tariff_ref,
    tariff_id,
    base_freight,
    list_base_freight,
    standard_factor,
    list_deviation_pct,
    abs(list_deviation_pct) > {{ var('list_price_tolerance_pct') }} as is_list_price_outlier,
    discount,
    net_freight,
    measure,
    measure_value,
    list_measure_value,
    band_code,
    is_per_shipment_price,
    diesel,
    toll,
    extras_total,
    insurance,
    net_total,
    cost,
    source_file,
    source_row,
    load_id,
    case
        when dq_status = 'ERROR' then 'ERROR'
        when dq_status = 'WARN' or cardinality(price_reasons) > 0 then 'WARN'
        else 'OK'
    end as dq_status,
    dq_reasons || price_reasons as dq_reasons
from checked
