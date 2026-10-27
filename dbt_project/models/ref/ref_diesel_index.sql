{{ config(alias='diesel_index') }}

-- Monthly diesel price; the floater of a shipment uses the month before its date.

select
    month::date                           as month,
    price_eur_per_l::numeric(6, 3)        as price_eur_per_l,
    source_note::text                     as source_note,
    source_file::text                     as source_file
from {{ ref('diesel_index') }}
where dq_status <> 'ERROR'
