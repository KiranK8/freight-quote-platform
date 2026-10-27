-- The extras of a shipment, one row per item of the free text:
--   new layout  "Avis 15,00; HB 25,00; PT 4x4,50"
--   old layout  "AVIS 12,00/HB 24,15/PT 1x4,35"
-- Label -> charge code through the seed charge_alias (lower case); "PT 4x4,50" = 4 x 4.50.
-- A negative amount is a sign error (NEGATIVE_AMOUNT_SIGN_CORRECTED, WARN); a label not in
-- the charge list ("Messezuschlag") is CHARGE_UNKNOWN (ERROR, reviewed).

with items as (
    select
        s.shipment_no,
        s.ship_date,
        s.is_counted,
        s.source_file,
        s.source_row,
        s.load_id,
        t.item,
        t.position
    from {{ ref('shipment') }} as s
    cross join lateral regexp_split_to_table(s.extras_text, '\s*[;/]\s*') with ordinality as t (item, position)
    where s.extras_text is not null and btrim(t.item) <> ''
),

parsed as (
    select
        i.*,
        regexp_match(i.item, '^(.*?)\s+(-?\d+)\s*x\s*(-?[\d.]*\d,\d{2})\s*$') as with_qty,
        regexp_match(i.item, '^(.*?)\s+(-?[\d.]*\d,\d{2})\s*$') as plain
    from items as i
),

amounts as (
    select
        p.*,
        btrim(coalesce(p.with_qty[1], p.plain[1])) as label,
        case when p.with_qty is not null then p.with_qty[2]::int end as quantity,
        case when p.with_qty is not null then {{ parse_german_decimal('p.with_qty[3]') }} end as unit_amount,
        case
            when p.with_qty is not null then round(p.with_qty[2]::int * {{ parse_german_decimal('p.with_qty[3]') }}, 2)
            else {{ parse_german_decimal('p.plain[2]') }}
        end as stated_amount
    from parsed as p
)

select
    a.shipment_no,
    a.position,
    a.item as item_text,
    a.label,
    ca.charge_code,
    a.quantity,
    abs(a.unit_amount) as unit_amount,
    abs(a.stated_amount) as amount,
    a.stated_amount,
    a.ship_date,
    a.is_counted,
    a.source_file,
    a.source_row,
    a.load_id,
    {{ dq_status(
        reasons([
            "case when a.stated_amount is null then 'EXTRA_UNREADABLE' end",
            "case when a.stated_amount is not null and ca.charge_code is null then 'CHARGE_UNKNOWN' end",
        ]),
        reasons(["case when a.stated_amount < 0 then 'NEGATIVE_AMOUNT_SIGN_CORRECTED' end"])
    ) }} as dq_status,
    {{ reasons([
        "case when a.stated_amount is null then 'EXTRA_UNREADABLE' end",
        "case when a.stated_amount is not null and ca.charge_code is null then 'CHARGE_UNKNOWN' end",
        "case when a.stated_amount < 0 then 'NEGATIVE_AMOUNT_SIGN_CORRECTED' end",
    ]) }} as dq_reasons
from amounts as a
left join {{ ref('charge_alias') }} as ca on ca.normalized_name = lower(a.label)
