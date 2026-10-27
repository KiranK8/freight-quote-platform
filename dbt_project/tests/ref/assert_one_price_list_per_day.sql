-- Exactly one price list version is valid on every day:
-- 1. for every price list (STD, KT-..., GRP-...) on every day between its first start and
--    its last end, and
-- 2. for every contract on every day of the contract (the price list it names).
-- Returns the days with none or several versions.

with spans as (
    select tariff_ref, min(valid_from) as first_day, max(valid_to) as end_day
    from {{ ref('ref_tariff') }}
    group by tariff_ref
),

ref_days as (
    select s.tariff_ref, d::date as day, 'PRICE_LIST' as checked_for
    from spans as s
    cross join lateral generate_series(s.first_day, s.end_day - 1, interval '1 day') as d
),

contract_days as (
    select c.tariff_ref, d::date as day, c.contract_id as checked_for
    from {{ ref('ref_customer_contract') }} as c
    cross join lateral generate_series(c.valid_from, c.valid_to - 1, interval '1 day') as d
),

all_days as (
    select * from ref_days
    union all
    select * from contract_days
)

select a.checked_for, a.tariff_ref, a.day, count(t.tariff_id) as versions
from all_days as a
left join {{ ref('ref_tariff') }} as t
    on t.tariff_ref = a.tariff_ref and t.valid_from <= a.day and a.day < t.valid_to
group by a.checked_for, a.tariff_ref, a.day
having count(t.tariff_id) <> 1
