-- One row per price of a price table: zone, weight bracket (from, to], unit, price.
-- Only tables of the price list versions in silver.tariff (re-delivery, decision 92).
-- Brackets: "2001-2500" -> (2000, 2500]; "bis 50 kg" starts where the previous bracket of
-- the zone ends. A gap between two brackets ("1501-1999" followed by "2001-2500") is
-- closed by extending the lower bracket to the next start (BRACKET_GAP_CLOSED, WARN); an
-- overlap is an ERROR. Unit: the Einheit column or bracket label ("je Sendung",
-- "pauschal" -> PER_SHIPMENT; "100 kg" -> PER_100KG), else the footnote rule "Sendungen
-- bis 100 kg: Preis je Sendung", else PER_100KG. "auf Anfrage": no price, on_request.

with lines as (
    select
        x.*,
        e.number_locale,
        t.tariff_id,
        t.tariff_ref,
        t.valid_from,
        t.valid_to,
        t.footnote_text,
        t.dq_status as tariff_dq_status
    from {{ source('bronze', 'extracted_tariff_line') }} as x
    join {{ ref('extraction_versions') }} as e using (extraction_id)
    join {{ ref('tariff') }} as t on t.extraction_id = x.extraction_id and t.table_no = x.table_no
),

parsed as (
    select
        l.*,
        (regexp_match(l.zone_text, '(\d+)'))[1]::int as zone,
        {{ parse_weight_range('l.bracket_text', 'from') }} as label_from,
        {{ parse_weight_range('l.bracket_text', 'to') }} as kg_to_label,
        {{ parse_cell_number('l.price_text', 'l.price_value_type', 'l.number_locale') }} as price,
        l.price_text ~* 'auf\s+anfrage' as on_request
    from lines as l
),

with_from as (
    select
        p.*,
        coalesce(
            p.label_from,
            lag(p.kg_to_label) over (partition by p.extraction_id, p.table_no, p.zone order by p.kg_to_label),
            0
        ) as kg_from
    from parsed as p
),

with_next as (
    select
        w.*,
        lead(w.kg_from) over (partition by w.extraction_id, w.table_no, w.zone order by w.kg_to_label)
            as next_from
    from with_from as w
),

finished as (
    select
        n.*,
        case when n.next_from > n.kg_to_label then n.next_from else n.kg_to_label end as kg_to,
        case
            when n.unit_text ~* 'sendung|pauschal' then 'PER_SHIPMENT'
            when n.unit_text ~* '100\s*kg' then 'PER_100KG'
            when n.bracket_text ~* 'sendung|pauschal' then 'PER_SHIPMENT'
            when n.footnote_text ~* 'bis 100 kg[^|]*je Sendung' and n.kg_to_label <= 100 then 'PER_SHIPMENT'
            else 'PER_100KG'
        end as unit,
        case
            when n.unit_text is not null then 'UNIT_COLUMN'
            when n.bracket_text ~* 'sendung|pauschal' then 'BRACKET_LABEL'
            when n.footnote_text ~* 'bis 100 kg[^|]*je Sendung' and n.kg_to_label <= 100 then 'FOOTNOTE'
            else 'DEFAULT_PER_100KG'
        end as unit_source,
        {{ reasons([
            "case when n.zone is null then 'ZONE_UNREADABLE' end",
            "case when n.kg_to_label is null then 'BRACKET_UNREADABLE' end",
            "case when n.price is null and not n.on_request then 'PRICE_UNREADABLE' end",
            "case when n.price < 0 then 'PRICE_NEGATIVE' end",
            "case when n.next_from < n.kg_to_label then 'BRACKET_OVERLAP' end",
            "case when n.tariff_dq_status = 'ERROR' then 'PRICE_LIST_ERROR' end",
        ]) }} as dq_errors,
        {{ reasons([
            "case when n.next_from > n.kg_to_label then 'BRACKET_GAP_CLOSED' end",
            "case when n.on_request then 'PRICE_ON_REQUEST' end",
        ]) }} as dq_warnings
    from with_next as n
)

select
    tariff_id || '/' || zone || '/' || kg_from as tariff_line_id,
    tariff_id,
    tariff_ref,
    valid_from,
    valid_to,
    zone,
    kg_from,
    kg_to,
    kg_to_label,
    unit,
    unit_source,
    price,
    on_request,
    zone_text,
    bracket_text,
    unit_text,
    price_text,
    extraction_id,
    table_no,
    sheet,
    source_ref,
    refs,
    confidence,
    load_id,
    source_file,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from finished
