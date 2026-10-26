-- The island surcharge applies exactly to islands reached by ferry (the Sylt rail car
-- shuttle is recorded as FERRY). Returns rows that break the rule.

select plz, island, connection, surcharge_applies
from {{ ref('island_postcode') }}
where surcharge_applies <> (connection = 'FERRY')
