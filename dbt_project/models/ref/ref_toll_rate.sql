{{ config(alias='toll_rate') }}

-- Toll rates in cent per km (information; prices use toll percentages, open question).

select
    weight_class::text                    as weight_class,
    axles::text                           as axles,
    emission_class::text                  as emission_class,
    co2_class::smallint                   as co2_class,
    ct_per_km::numeric(8, 2)              as ct_per_km,
    valid_from::date                      as valid_from,
    valid_to::date                        as valid_to,
    source_file::text                     as source_file
from {{ ref('toll_rate') }}
where dq_status <> 'ERROR'
