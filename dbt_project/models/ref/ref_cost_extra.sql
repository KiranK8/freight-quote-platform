{{ config(alias='cost_extra') }}

-- Extra costs of the subcontractors per charge code and cost version.

select
    charge_code::text                     as charge_code,
    calc_method::text                     as calc_method,
    value::numeric(12, 4)                 as value,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    name_de::text                         as name_de,
    source_file::text                     as source_file
from {{ ref('cost_extra') }}
where dq_status <> 'ERROR'
