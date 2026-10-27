-- parse_percent: percentages as written in contracts and catalogues.

with cases (input, expected) as (
    values
        ('8', 8::numeric),
        ('9,5 %', 9.5),
        ('5,5 Prozent', 5.5),
        ('8 v.H.', 8),
        ('kein', 0),
        ('keinen Rabatt', 0),
        ('12,0', 12.0),
        ('viel', null)
)

select input, expected, {{ parse_percent('input') }} as actual
from cases
where {{ parse_percent('input') }} is distinct from expected
