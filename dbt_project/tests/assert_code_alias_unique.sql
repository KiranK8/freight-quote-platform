-- code_alias: each spelling is unique within its domain (else a code would be ambiguous).
-- Returns the duplicated spellings (the test fails if any are found).

select domain, normalized_name, count(*) as rows_found
from {{ ref('code_alias') }}
group by domain, normalized_name
having count(*) > 1
