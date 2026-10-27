-- convert_end_inclusive, validity_from and validity_to: "bis 31.12.2025" -> valid_to
-- 2026-01-01 (the end day is excluded in the platform, decision 19).

with cases (input, expected_from, expected_to) as (
    values
        ('gültig vom 01.01.2026 bis 31.12.2026', date '2026-01-01', date '2027-01-01'),
        ('gültig vom 01.11.2024 bis 31.12.2025', date '2024-11-01', date '2026-01-01'),
        ('Tabelle B – gültig ab 01.12.2025', date '2025-12-01', null::date),
        ('bis 31.12.2025', date '2025-12-31', date '2026-01-01'),
        ('ohne Datum', null, null)
)

select input, expected_from, expected_to,
       {{ validity_from('input') }} as actual_from,
       {{ validity_to('input') }} as actual_to
from cases
where {{ validity_to('input') }} is distinct from expected_to
   or ({{ validity_from('input') }} is distinct from expected_from and input !~ '^bis')
