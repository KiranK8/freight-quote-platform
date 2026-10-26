-- Germany has more than 8,000 postcodes; fewer means an incomplete load.
-- Returns one row (failure) if the count is too low.
select count(*) as postcodes from {{ ref('postal_code') }}
having count(*) <= 8000
