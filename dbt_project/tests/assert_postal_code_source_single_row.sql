-- ref.postal_code_source must name exactly one postcode load. Returns a row if not.
select count(*) as loads from {{ ref('postal_code_source') }}
having count(*) <> 1
