-- Weight brackets of every price list version and zone start at 0 and touch exactly:
-- each bracket starts where the previous one ends (no gap, no overlap).
-- Returns the brackets that break the rule.

with ordered as (
    select
        tariff_id, zone, kg_from, kg_to,
        lag(kg_to) over (partition by tariff_id, zone order by kg_from) as previous_to,
        row_number() over (partition by tariff_id, zone order by kg_from) as position
    from {{ ref('ref_tariff_line') }}
)

select *
from ordered
where (position = 1 and kg_from <> 0)
   or (position > 1 and kg_from <> previous_to)
   or kg_to <= kg_from
