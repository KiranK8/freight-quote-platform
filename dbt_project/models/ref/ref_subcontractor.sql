{{ config(alias='subcontractor') }}

-- Subcontractors and the postcode areas (first digit of the delivery postcode) they serve.

select
    sub_id::text                          as sub_id,
    name::text                            as name,
    areas::text[]                         as areas,
    source_file::text                     as source_file
from {{ ref('subcontractor') }}
where dq_status <> 'ERROR'
