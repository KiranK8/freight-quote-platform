-- Every normalized_name must equal the raw name in lower case without surrounding
-- spaces; the pricing engine normalises incoming text the same way before matching.
-- Returns the rows that break the rule (the test fails if any are found).

select 'charge_alias' as seed, raw_name, normalized_name
from {{ ref('charge_alias') }}
where normalized_name <> lower(trim(raw_name))

union all

select 'packaging_alias' as seed, raw_name, normalized_name
from {{ ref('packaging_alias') }}
where normalized_name <> lower(trim(raw_name))
