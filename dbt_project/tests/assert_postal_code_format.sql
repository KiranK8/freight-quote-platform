-- Every postcode has exactly five digits. Returns the rows that break the rule.
select plz from {{ ref('postal_code') }}
where plz !~ '^[0-9]{5}$'
