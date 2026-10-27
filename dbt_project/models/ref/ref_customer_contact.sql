{{ config(alias='customer_contact') }}

-- Contact person of each current customer (only the new ERP export has contacts).

select
    customer_no::text                     as customer_no,
    contact::text                         as contact_name,
    email::text                           as email,
    phone::text                           as phone
from {{ ref('customer_snapshot') }}
where dbt_valid_to is null and contact is not null
