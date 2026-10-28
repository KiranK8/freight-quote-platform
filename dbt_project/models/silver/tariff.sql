-- One row per price table found in a price list. Re-delivery (decision 92): every file
-- version is read; per price list and validity start the newest version containing it
-- wins, periods only in older versions stay.
-- Identity from the file: standard_groupage -> STD (owner STANDARD), customer_<no> ->
-- KT-<no> (CUSTOMER), group_<name> -> GRP-<NAME> (GROUP). Validity from the text nearest
-- above the table: "gültig vom A bis B" -> [A, B + 1 day); "gültig ab A" ends where the
-- sheet's own validity ends. Two versions of one price list must not overlap: a later
-- version starting before the earlier one ends is moved to that end and flagged
-- VALIDITY_OVERLAP_ADJUSTED (reviewed) - the earlier version is the one in force.

with extracted as (
    select
        x.*,
        e.logical_key,
        e.file_version,
        e.file_name,
        e.number_locale
    from {{ source('bronze', 'extracted_tariff') }} as x
    join {{ ref('extraction_versions') }} as e using (extraction_id)
),

named as (
    select
        x.*,
        split_part(x.logical_key, ':', 2) as file_key,
        {{ validity_from('x.validity_text') }} as stated_from,
        coalesce(
            {{ validity_to('x.validity_text') }},
            case when x.validity_text !~* 'bis' then {{ validity_to('x.sheet_validity_text') }} end
        ) as stated_to,
        {{ parse_german_decimal('x.minimum_text') }} as minimum_charge
    from extracted as x
),

current_periods as (
    {{ newest_version_per_period('named', ['stated_from']) }}
),

identified as (
    select
        n.*,
        case
            when n.file_key = 'standard_groupage' then 'STANDARD'
            when n.file_key ~ '^customer_\d+$' then 'CUSTOMER'
            when n.file_key ~ '^group_' then 'GROUP'
        end as owner,
        case
            when n.file_key ~ '^customer_\d+$' then (regexp_match(n.file_key, '(\d+)$'))[1]
            when n.file_key ~ '^group_' then upper(regexp_replace(n.file_key, '^group_', ''))
            else ''
        end as owner_ref
    from current_periods as n
),

referenced as (
    select
        i.*,
        case i.owner
            when 'STANDARD' then 'STD'
            when 'CUSTOMER' then 'KT-' || i.owner_ref
            when 'GROUP' then 'GRP-' || i.owner_ref
        end as tariff_ref
    from identified as i
),

adjusted as (
    select
        r.*,
        lag(r.stated_to) over (partition by r.tariff_ref order by r.stated_from, r.table_no)
            as previous_to
    from referenced as r
)

select
    tariff_ref || '-' || to_char(greatest(stated_from, coalesce(previous_to, stated_from)), 'YYYYMMDD')
        as tariff_id,
    tariff_ref,
    owner,
    owner_ref,
    coalesce(document_title_text, table_title_text) as name,
    greatest(stated_from, coalesce(previous_to, stated_from)) as valid_from,
    stated_to as valid_to,
    stated_from,
    minimum_charge,
    validity_text,
    sheet_validity_text,
    footnote_text,
    orientation,
    extraction_id,
    table_no,
    sheet,
    source_ref,
    refs,
    confidence,
    logical_key,
    file_version,
    file_name as source_file,
    load_id,
    {{ dq_status(
        reasons([
            "case when owner is null then 'PRICE_LIST_UNKNOWN' end",
            "case when stated_from is null then 'VALIDITY_MISSING' end",
            "case when stated_to <= greatest(stated_from, coalesce(previous_to, stated_from)) then 'VALIDITY_END_BEFORE_START' end",
        ]),
        reasons([
            "case when previous_to > stated_from then 'VALIDITY_OVERLAP_ADJUSTED' end",
            "case when minimum_charge is null then 'MINIMUM_CHARGE_MISSING' end",
            "case when stated_to is null then 'VALIDITY_OPEN_END' end",
        ])
    ) }} as dq_status,
    {{ reasons([
        "case when owner is null then 'PRICE_LIST_UNKNOWN' end",
        "case when stated_from is null then 'VALIDITY_MISSING' end",
        "case when stated_to <= greatest(stated_from, coalesce(previous_to, stated_from)) then 'VALIDITY_END_BEFORE_START' end",
        "case when previous_to > stated_from then 'VALIDITY_OVERLAP_ADJUSTED' end",
        "case when minimum_charge is null then 'MINIMUM_CHARGE_MISSING' end",
        "case when stated_to is null then 'VALIDITY_OPEN_END' end",
    ]) }} as dq_reasons
from adjusted
