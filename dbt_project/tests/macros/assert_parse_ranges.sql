-- parse_weight_range and parse_km_range: (from, to] bands from labels.

with weight_cases (input, expected_from, expected_to) as (
    values
        ('1-30', 0, 30),
        ('31-50', 30, 50),
        ('2001-2500', 2000, 2500),
        ('2.001-2.500 kg', 2000, 2500),
        ('1-30 kg (je Sendung)', 0, 30),
        ('1501-1999', 1500, 1999),
        ('bis 30 kg pauschal je Sendung', null::int, 30),
        ('auf Anfrage', null, null)
),

km_cases (input, expected_from, expected_to) as (
    values
        ('0-100 km', 0, 100),
        ('101-250 km', 100, 250),
        ('über 750 km', 750, null::int),
        ('ab 750 km', 750, null)
)

select 'weight' as kind, input, expected_from, expected_to,
       {{ parse_weight_range('input', 'from') }} as actual_from,
       {{ parse_weight_range('input', 'to') }} as actual_to
from weight_cases
where {{ parse_weight_range('input', 'from') }} is distinct from expected_from
   or {{ parse_weight_range('input', 'to') }} is distinct from expected_to

union all

select 'km', input, expected_from, expected_to,
       {{ parse_km_range('input', 'from') }},
       {{ parse_km_range('input', 'to') }}
from km_cases
where {{ parse_km_range('input', 'from') }} is distinct from expected_from
   or {{ parse_km_range('input', 'to') }} is distinct from expected_to
