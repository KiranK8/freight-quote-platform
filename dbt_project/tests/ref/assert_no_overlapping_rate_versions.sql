-- Versions of the same rate never overlap in time (one value per day):
-- surcharge per charge code, FTL rate per vehicle and band, part load rate per band,
-- cost rate per subcontractor / zone / bracket or vehicle / band, cost extra per code.

with keyed as (
    select 'surcharge_rule' as model, charge_code as key, valid_from, valid_to
    from {{ ref('ref_surcharge_rule') }}
    union all
    select 'ftl_rate', vehicle || '/' || km_from, valid_from, valid_to from {{ ref('ref_ftl_rate') }}
    union all
    select 'part_load_rate', km_from::text, valid_from, valid_to from {{ ref('ref_part_load_rate') }}
    union all
    select 'cost_rate', service_type || '/' || coalesce(sub_id, vehicle) || '/' || coalesce(zone, 0)
           || '/' || coalesce(kg_from, km_from), valid_from, valid_to
    from {{ ref('ref_cost_rate') }}
    union all
    select 'cost_extra', charge_code, valid_from, valid_to from {{ ref('ref_cost_extra') }}
)

select a.model, a.key, a.valid_from, b.valid_from as overlapping_from
from keyed as a
join keyed as b
  on a.model = b.model and a.key = b.key and a.valid_from < b.valid_from
 and daterange(a.valid_from, a.valid_to) && daterange(b.valid_from, b.valid_to)
