-- One row per row of the two customer files (new ERP export, old system), latest file
-- versions only: typed, codes mapped, postcodes repaired where the rule is certain.
-- Nothing is dropped: problems are flagged in dq_status / dq_reasons.

with raw as (
    select r.*, f.source_name, f.logical_key, f.file_version, f.number_locale
    from {{ source('bronze', 'raw_customer') }} as r
    join {{ ref('file_version') }} as f on f.load_id = r.load_id and f.is_latest
),

typed as (
    select
        source_name,
        logical_key,
        file_version,
        load_id,
        source_file,
        row_number,
        btrim(customer_no)                                  as customer_no,
        name                                                as name_raw,
        btrim(name)                                         as name,
        nullif(btrim(street), '')                           as street,
        plz                                                 as plz_raw,
        {{ normalize_plz('plz') }}                          as plz,
        {{ plz_fix_reason('plz') }}                         as plz_fix,
        nullif(btrim(city), '')                             as city,
        nullif(btrim(contact), '')                          as contact,
        nullif(btrim(email), '')                            as email,
        nullif(btrim(phone), '')                            as phone,
        (regexp_match(payment_terms, '(\d+)'))[1]::int      as payment_terms_days,
        customer_group                                      as customer_group_raw,
        {{ code_lookup('CUSTOMER_GROUP', 'customer_group') }} as customer_group,
        {{ parse_number('credit_limit', 'number_locale') }} as credit_limit,
        status                                              as status_raw,
        {{ code_lookup('CUSTOMER_STATUS', 'status') }}      as status,
        row_number() over (
            partition by source_name, btrim(customer_no) order by row_number
        )                                                   as occurrence
    from raw
),

checked as (
    select
        t.*,
        {{ reasons([
            "case when t.customer_no !~ '^\d+$' then 'CUSTOMER_NO_MISSING' end",
            "case when p.plz is null then 'PLZ_UNKNOWN' end",
            "case when t.customer_group is null then 'CUSTOMER_GROUP_UNKNOWN' end",
            "case when t.status is null then 'STATUS_UNKNOWN' end",
        ]) }} as dq_errors,
        {{ reasons([
            "t.plz_fix",
            "case when t.name_raw <> btrim(t.name_raw) then 'NAME_SPACES_TRIMMED' end",
            "case when t.occurrence > 1 then 'DUPLICATE_ROW' end",
        ]) }} as dq_warnings
    from typed as t
    left join {{ ref('postal_code') }} as p on p.plz = t.plz
)

select
    source_name, logical_key, file_version, load_id, source_file, row_number,
    customer_no, name_raw, name, street, plz_raw, plz, city, contact, email, phone,
    payment_terms_days, customer_group_raw, customer_group, credit_limit, status_raw, status,
    occurrence > 1 as is_duplicate,
    {{ dq_status('dq_errors', 'dq_warnings') }} as dq_status,
    dq_errors || dq_warnings as dq_reasons
from checked
