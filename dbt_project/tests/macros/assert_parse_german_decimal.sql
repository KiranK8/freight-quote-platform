-- parse_german_decimal / parse_number: German numbers, never guessed.
-- Returns the cases with a wrong result (the test fails if any are found).

with cases (input, locale, expected) as (
    values
        ('1.500', 'de', 1500::numeric),
        ('1.500,50', 'de', 1500.50),
        ('15,80', 'de', 15.80),
        ('-16,15', 'de', -16.15),
        (' 293,56 ', 'de', 293.56),
        ('85.000,00', 'de', 85000.00),
        ('45', 'de', 45),
        ('1.5', 'de', null),          -- not German: one digit after the dot -> not guessed
        ('1,500.50', 'de', null),     -- English format in a German source -> not guessed
        ('abc', 'de', null),
        ('', 'de', null),
        ('1500.50', 'iso', 1500.50),
        ('15.8', 'iso', 15.8),
        ('1.500,50', 'iso', null)
)

select input, locale, expected, {{ parse_number('input', 'locale') }} as actual
from cases
where {{ parse_number('input', 'locale') }} is distinct from expected
