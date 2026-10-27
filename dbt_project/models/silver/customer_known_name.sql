-- Every name a customer is known by in the customer files (ERP name, old-system spelling),
-- with the normalised form used for matching names found in other files.

select distinct
    customer_no,
    name,
    {{ normalize_name('name') }} as normalized_name,
    source_name
from {{ ref('customer_source') }}
where dq_status <> 'ERROR' and name <> ''
