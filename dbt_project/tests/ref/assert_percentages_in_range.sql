-- Every percentage in the published reference data is between 0 and 100.

select 'customer_contract.discount_pct' as field, contract_id as id, discount_pct as value
from {{ ref('ref_customer_contract') }}
where discount_pct not between 0 and 100
union all
select 'customer_contract.diesel_fixed_pct', contract_id, diesel_fixed_pct
from {{ ref('ref_customer_contract') }}
where diesel_fixed_pct not between 0 and 100
union all
select 'customer_contract.toll_value (PERCENT)', contract_id, toll_value
from {{ ref('ref_customer_contract') }}
where toll_mode = 'PERCENT' and toll_value not between 0 and 100
union all
select 'surcharge_rule.value', surcharge_id, value
from {{ ref('ref_surcharge_rule') }}
where calc_method in ('PERCENT_OF_BASE', 'PERCENT_OF_GOODS_VALUE') and value not between 0 and 100
union all
select 'diesel_floater_band.surcharge_pct', price_from::text, surcharge_pct
from {{ ref('ref_diesel_floater_band') }}
where surcharge_pct not between 0 and 100
