-- normalize_plz (with plz_fix_reason) and normalize_name.

with plz_cases (input, expected, expected_fix) as (
    values
        ('20457', '20457', null::text),
        ('7389', '07389', 'PLZ_LEADING_ZERO_ADDED'),
        ('D-40476', '40476', 'PLZ_COUNTRY_PREFIX_REMOVED'),
        (' 20457 ', '20457', null),
        ('123', '123', null)
),

name_cases (input, expected) as (
    values
        ('Elbkante Industrietechnik GmbH', 'elbkante industrietechnik'),
        ('ELBKANTE INDUSTRIETECHNIK GMBH', 'elbkante industrietechnik'),
        ('Elbkante Industrietechnik G.m.b.H.', 'elbkante industrietechnik'),
        ('Elbkante Industrietechnik', 'elbkante industrietechnik'),
        ('Möwenstein Süßwaren GmbH', 'moewenstein suesswaren'),
        ('MOEWENSTEIN SUESSWAREN GMBH', 'moewenstein suesswaren'),
        ('Flussbogen Bürobedarf GmbH & Co. KG', 'flussbogen buerobedarf'),
        ('Flussbogen Bürobedarf GmbH & Co KG', 'flussbogen buerobedarf'),
        ('Rosenkamp Metallbau e.K.', 'rosenkamp metallbau'),
        ('Seeadler Kfz-Komponenten AG', 'seeadler kfz komponenten')
)

select 'plz' as kind, input, expected, {{ normalize_plz('input') }} as actual
from plz_cases
where {{ normalize_plz('input') }} is distinct from expected
   or {{ plz_fix_reason('input') }} is distinct from expected_fix

union all

select 'name', input, expected, {{ normalize_name('input') }}
from name_cases
where {{ normalize_name('input') }} is distinct from expected
