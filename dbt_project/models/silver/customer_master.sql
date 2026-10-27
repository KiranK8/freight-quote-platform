-- One row per customer number: the ERP record wins; customers only in the old system
-- come from there. Only rows without errors and without duplicates are used.
-- Source of the customer snapshot (SCD2) and of ref.customer.

with usable as (
    select *
    from {{ ref('customer_source') }}
    where dq_status <> 'ERROR' and not is_duplicate
),

ranked as (
    select
        *,
        row_number() over (
            partition by customer_no
            order by (source_name = 'customers_erp') desc, row_number
        ) as pick,
        bool_or(source_name = 'customers_erp') over (partition by customer_no)    as in_erp_file,
        bool_or(source_name = 'customers_legacy') over (partition by customer_no) as in_legacy_file
    from usable
)

select
    customer_no,
    name,
    (regexp_match(name, '(GmbH & Co\. KG|GmbH|AG|KG|e\.K\.)$', 'i'))[1] as legal_form,
    street,
    plz,
    city,
    contact,
    email,
    phone,
    payment_terms_days,
    customer_group,
    credit_limit,
    status,
    in_erp_file,
    in_legacy_file,
    source_name as master_source,
    load_id,
    source_file,
    row_number as source_row,
    dq_status,
    dq_reasons
from ranked
where pick = 1
