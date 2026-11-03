-- Service = service level (what the customer chose: Standard, Express, ...) x service type
-- (what the engine priced: groupage, part load, full truck). service_key -1 = unknown.

with combos as (
    select distinct service_level, service_type from {{ source('quote', 'quote') }}
    union
    select distinct coalesce(service_level, 'STANDARD'), service_type
    from {{ ref('shipment') }}
    where is_counted and service_type is not null
)

select
    row_number() over (order by c.service_level, c.service_type)::int  as service_key,
    c.service_level,
    coalesce(l.name_de, c.service_level)                               as service_level_de,
    coalesce(l.name_en, c.service_level)                               as service_level_en,
    c.service_type,
    case c.service_type
        when 'GROUPAGE' then 'Stückgut' when 'PART_LOAD' then 'Teilladung'
        when 'FTL' then 'Komplettladung' else c.service_type
    end                                                                as service_type_de,
    l.transit_days
from combos as c
left join {{ ref('service_level') }} as l on l.code = c.service_level

union all

select -1, null, 'unbekannt', 'unknown', null, 'unbekannt', null
