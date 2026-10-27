-- One row per contract document (latest file version, latest extraction): the terms found
-- by the contract extractor, interpreted. "bis 31.12.2026" -> valid_to 2027-01-01,
-- "8 v.H." -> 8.00, "Haustarif 2026" -> price list STD.
-- The customer is the number in the contract if its name agrees; otherwise the customer
-- whose name it is (flagged CUSTOMER_NO_MISMATCH and reviewed). Terms extracted with a
-- confidence below term_review_confidence are flagged LOW_CONFIDENCE_<pattern> and reviewed.

with terms as (
    select
        t.*,
        e.logical_key,
        e.file_version,
        e.file_name,
        e.number_locale
    from {{ source('bronze', 'extracted_contract_term') }} as t
    join {{ ref('extraction_latest') }} as e using (extraction_id)
),

per_term as (
    select
        load_id,
        logical_key,
        file_version,
        file_name,
        term,
        count(*) as hits,
        count(distinct coalesce(value_text, '') || '|' || coalesce(value2_text, '')
                       || '|' || coalesce(detail_text, '')) as distinct_values,
        (array_agg(value_text order by confidence desc, block_no))[1] as value_text,
        (array_agg(value2_text order by confidence desc, block_no))[1] as value2_text,
        (array_agg(detail_text order by confidence desc, block_no))[1] as detail_text,
        (array_agg(pattern_id order by confidence desc, block_no))[1] as pattern_id,
        (array_agg(evidence_text order by confidence desc, block_no))[1] as evidence_text,
        (array_agg(source_ref order by confidence desc, block_no))[1] as source_ref,
        max(confidence) as confidence
    from terms
    group by load_id, logical_key, file_version, file_name, term
),

pivot as (
    select
        load_id,
        logical_key,
        file_version,
        file_name,
        split_part(split_part(logical_key, ':', 2), '_', 1) as file_customer_no,
        max(value_text) filter (where term = 'CONTRACT_ID') as contract_id,
        max(value_text) filter (where term = 'CUSTOMER') as customer_no_text,
        max(value2_text) filter (where term = 'CUSTOMER') as customer_name_text,
        max(value_text) filter (where term = 'VALIDITY') as validity_value,
        max(value2_text) filter (where term = 'VALIDITY') as validity_value2,
        max(detail_text) filter (where term = 'VALIDITY') as validity_detail,
        max(value_text) filter (where term = 'PRICE_BASIS') as price_basis_text,
        max(value_text) filter (where term = 'DISCOUNT') as discount_text,
        max(detail_text) filter (where term = 'DISCOUNT') as discount_detail,
        max(value_text) filter (where term = 'DIESEL') as diesel_text,
        max(detail_text) filter (where term = 'DIESEL') as diesel_mode,
        max(value_text) filter (where term = 'TOLL') as toll_text,
        max(detail_text) filter (where term = 'TOLL') as toll_mode,
        max(value_text) filter (where term = 'PAYMENT_TERMS') as payment_text,
        array_remove(array_agg(case when distinct_values > 1 then 'TERM_CONFLICT_' || term end), null)
            as conflicts,
        array_remove(array_agg(case when confidence < {{ var('term_review_confidence') }}
                                    then 'LOW_CONFIDENCE_' || pattern_id end), null)
            as low_confidence,
        min(confidence) as min_confidence,
        jsonb_object_agg(term, evidence_text) as evidence,
        jsonb_object_agg(term, source_ref) as refs,
        jsonb_object_agg(term, pattern_id) as patterns
    from per_term
    group by load_id, logical_key, file_version, file_name
),

typed as (
    select
        p.*,
        case
            when p.validity_detail = 'YEAR_ONLY' then make_date(p.validity_value::int, 1, 1)
            else {{ parse_date_de('p.validity_value') }}
        end as valid_from,
        case
            when p.validity_detail = 'YEAR_ONLY' then make_date(p.validity_value::int + 1, 1, 1)
            else {{ convert_end_inclusive(parse_date_de('p.validity_value2')) }}
        end as valid_to,
        case
            when p.price_basis_text ~* '^Kundentarif' then 'CUSTOMER'
            when p.price_basis_text ~* '^Verbandstarif' then 'GROUP'
            when p.price_basis_text ~* '^Haustarif' then 'STANDARD'
        end as price_basis,
        case
            when p.price_basis_text ~* '^Kundentarif' then (regexp_match(p.price_basis_text, '(KT-\d+)'))[1]
            when p.price_basis_text ~* '^Verbandstarif' then (regexp_match(p.price_basis_text, '(GRP-[A-Z_]+)'))[1]
            when p.price_basis_text ~* '^Haustarif' then 'STD'
        end as tariff_ref,
        (regexp_match(p.price_basis_text, '^Haustarif\s+(\d{4})'))[1]::int as price_basis_year,
        case when p.discount_detail = 'NONE' then 0::numeric
             else {{ parse_percent('p.discount_text') }} end as discount_pct,
        case when p.diesel_mode = 'FIXED' then {{ parse_percent('p.diesel_text') }} end as diesel_fixed_pct,
        case
            when p.toll_mode = 'PERCENT' then {{ parse_percent('p.toll_text') }}
            when p.toll_mode = 'PER_KM' then {{ parse_german_decimal('p.toll_text') }}
        end as toll_value,
        p.payment_text::int as payment_terms_days
    from pivot as p
),

matched as (
    select
        t.*,
        num.customer_no as number_customer,
        nm.customer_no as name_customer
    from typed as t
    left join {{ ref('customer_master') }} as num on num.customer_no = t.customer_no_text
    left join {{ ref('customer_match') }} as nm on nm.raw_name = btrim(t.customer_name_text)
),

checked as (
    select
        m.*,
        case
            when m.number_customer is not null
                 and (m.name_customer is null or m.name_customer = m.number_customer)
                then m.number_customer
            when m.name_customer is not null then m.name_customer
        end as customer_no,
        {{ reasons([
            "case when m.contract_id is null then 'CONTRACT_ID_MISSING' end",
            "case when m.number_customer is null and m.name_customer is null then 'CUSTOMER_UNKNOWN' end",
            "case when m.valid_from is null or m.valid_to is null then 'VALIDITY_MISSING' end",
            "case when m.valid_to <= m.valid_from then 'VALIDITY_END_BEFORE_START' end",
            "case when m.tariff_ref is null then 'PRICE_BASIS_MISSING' end",
            "case when m.discount_pct is null or m.discount_pct not between 0 and 100 then 'DISCOUNT_INVALID' end",
            "case when m.diesel_mode is null or (m.diesel_mode = 'FIXED' and m.diesel_fixed_pct is null) then 'DIESEL_TERM_MISSING' end",
            "case when m.toll_mode is null or (m.toll_mode in ('PERCENT', 'PER_KM') and m.toll_value is null) then 'TOLL_TERM_MISSING' end",
            "case when m.payment_terms_days is null then 'PAYMENT_TERMS_MISSING' end",
            "case when cardinality(m.conflicts) > 0 then 'TERM_CONFLICT' end",
        ]) }} as dq_errors,
        {{ reasons([
            "case when m.number_customer is distinct from m.name_customer and m.name_customer is not null then 'CUSTOMER_NO_MISMATCH' end",
            "case when m.validity_detail = 'YEAR_ONLY' then 'VALIDITY_YEAR_ONLY' end",
            "case when m.discount_detail = 'TABLE' then 'DISCOUNT_FROM_TABLE' end",
            "case when m.price_basis_year is not null and m.price_basis_year <> extract(year from m.valid_from) then 'PRICE_BASIS_YEAR_DIFFERS' end",
        ]) }} || m.low_confidence as dq_warnings
    from matched as m
)

select
    contract_id,
    customer_no,
    customer_no_text,
    customer_name_text,
    file_customer_no,
    valid_from,
    valid_to,
    price_basis,
    tariff_ref,
    discount_pct,
    coalesce(diesel_mode, 'UNKNOWN') as diesel_mode,
    diesel_fixed_pct,
    coalesce(toll_mode, 'UNKNOWN') as toll_mode,
    toll_value,
    payment_terms_days,
    min_confidence,
    patterns,
    evidence,
    refs,
    logical_key,
    file_version,
    file_name as source_file,
    load_id,
    cardinality(low_confidence) > 0
        or 'CUSTOMER_NO_MISMATCH' = any(dq_warnings) as needs_review,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
