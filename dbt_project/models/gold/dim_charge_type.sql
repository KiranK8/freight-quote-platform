-- Price line types (base freight, diesel, toll, extras ...) from the seed charge_type.
-- charge_type_key -1 = a code not in the list.

select
    row_number() over (order by sort_order, charge_code)::int  as charge_type_key,
    charge_code,
    name_de,
    name_en,
    category,
    sort_order
from {{ ref('charge_type') }}

union all

select -1, null, 'unbekannt', 'unknown', null, null
