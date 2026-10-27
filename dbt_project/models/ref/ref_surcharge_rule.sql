{{ config(alias='surcharge_rule') }}

-- Surcharge rules: charge code, calculation method, value, minimum, maximum, trigger
-- (when and how it applies) and validity. calc_method: PERCENT_OF_BASE (base = the net
-- freight after discount, trigger.basis), PER_SHIPMENT, PER_UNIT (trigger.unit),
-- PER_KM, PER_100KG, PERCENT_OF_GOODS_VALUE, PER_HOUR (trigger.per, free_minutes).

select
    (charge_code || '-' || to_char(valid_from, 'YYYYMMDD'))::text as surcharge_id,
    charge_code::text                     as charge_code,
    calc_method::text                     as calc_method,
    value::numeric(12, 4)                 as value,
    min_amount::numeric(12, 2)            as min_amount,
    max_amount::numeric(12, 2)            as max_amount,
    trigger::jsonb                        as trigger,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    name_de::text                         as name_de,
    source_file::text                     as source_file,
    sheet::text                           as sheet,
    source_ref::text                      as cell_ref
from {{ ref('surcharge') }}
where dq_status <> 'ERROR'
