{#
  Customer master as a slowly changing dimension, type 2 (SCD2): when a customer's data
  changes in the source files, the old row gets dbt_valid_to (closed) and a new row starts.
  The history of every customer is kept; ref.customer reads from here.
  Strategy "check": dbt compares the listed columns on every run (dbt snapshot / dbt build).
#}

{% snapshot customer_snapshot %}

{{
    config(
        target_schema='silver',
        unique_key='customer_no',
        strategy='check',
        check_cols=['name', 'legal_form', 'street', 'plz', 'city', 'contact', 'email', 'phone',
                    'payment_terms_days', 'customer_group', 'credit_limit', 'status'],
        invalidate_hard_deletes=True
    )
}}

select
    customer_no,
    name,
    legal_form,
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
    master_source,
    source_file,
    load_id
from {{ ref('customer_master') }}

{% endsnapshot %}
