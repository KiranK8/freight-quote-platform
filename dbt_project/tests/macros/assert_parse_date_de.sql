-- parse_date_de: day always first; ISO; old system yyyymmdd; Excel day numbers; long form.
-- Impossible dates give NULL instead of failing.

with cases (input, expected) as (
    values
        ('02.03.2026', date '2026-03-02'),
        ('2.3.2026', date '2026-03-02'),
        ('1.2.26', date '2026-02-01'),
        ('2026-02-01', date '2026-02-01'),
        ('20241202', date '2024-12-02'),
        ('45658', date '2025-01-01'),
        ('46083', date '2026-03-02'),
        ('1. Januar 2026', date '2026-01-01'),
        ('31. Dezember 2026', date '2026-12-31'),
        ('1. März 2026', date '2026-03-01'),
        ('31.02.2026', null::date),
        ('13.13.2026', null),
        ('12345', null),
        ('morgen', null),
        ('', null)
)

select input, expected, {{ parse_date_de('input') }} as actual
from cases
where {{ parse_date_de('input') }} is distinct from expected
