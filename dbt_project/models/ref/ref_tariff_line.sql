{{ config(alias='tariff_line') }}

-- Prices of the published price lists: zone, weight bracket (kg_from, kg_to], unit and
-- price; on_request = no price ("auf Anfrage", quote goes to review). Lineage to the cell.

select
    l.tariff_line_id::text                as tariff_line_id,
    l.tariff_id::text                     as tariff_id,
    l.zone::smallint                      as zone,
    l.kg_from::integer                    as kg_from,
    l.kg_to::integer                      as kg_to,
    l.unit::text                          as unit,
    l.price::numeric(12, 4)               as price,
    l.on_request::boolean                 as on_request,
    l.dq_status::text                     as dq_status,
    l.source_file::text                   as source_file,
    l.sheet::text                         as sheet,
    l.source_ref::text                    as cell_ref
from {{ ref('tariff_line') }} as l
join {{ ref('tariff') }} as t on t.tariff_id = l.tariff_id and t.dq_status <> 'ERROR'
where l.dq_status <> 'ERROR'
