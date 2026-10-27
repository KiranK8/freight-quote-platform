-- Every contract names a price list that exists in ref.tariff.

select c.contract_id, c.tariff_ref
from {{ ref('ref_customer_contract') }} as c
where not exists (select 1 from {{ ref('ref_tariff') }} as t where t.tariff_ref = c.tariff_ref)
