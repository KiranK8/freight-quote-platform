{{ config(alias='cost_rate') }}

-- Purchase prices: GROUPAGE per subcontractor, zone and weight bracket (EUR per shipment
-- or per 100 kg); FTL per vehicle and distance band (EUR per km, all subcontractors).

select
    service_type::text                    as service_type,
    sub_id::text                          as sub_id,
    zone::smallint                        as zone,
    kg_from::integer                      as kg_from,
    kg_to::integer                        as kg_to,
    vehicle::text                         as vehicle,
    km_from::integer                      as km_from,
    km_to::integer                        as km_to,
    unit::text                            as unit,
    cost::numeric(12, 4)                  as cost,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    source_file::text                     as source_file,
    sheet::text                           as sheet,
    source_ref::text                      as cell_ref
from {{ ref('cost_rate') }}
where dq_status <> 'ERROR'
