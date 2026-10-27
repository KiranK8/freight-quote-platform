-- Which customer a name found in a source file means, with data quality columns.
-- The decision itself is in customer_match_decision (decision 61).

select
    d.*,
    case when d.needs_review then 'ERROR' else 'OK' end as dq_status,
    case when d.needs_review then array['CUSTOMER_' || d.match_method] else array[]::text[] end
        as dq_reasons
from {{ ref('customer_match_decision') }} as d
