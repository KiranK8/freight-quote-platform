{{ config(post_hook="create unique index if not exists dim_date_key on {{ this }} (date_key)") }}

-- Calendar 2024-2030 (shipment history from 2024, quotes from 2026). date_key = YYYYMMDD;
-- -1 = unknown date. Its date is 2023-12-31, the day before the calendar: Power BI's "mark
-- as date table" needs dates without blanks and without gaps (is_unknown marks the row).
-- Weekends are marked; public holidays are not (they differ by state).

with days as (
    select d::date as day
    from generate_series(date '2024-01-01', date '2030-12-31', interval '1 day') as d
)

select
    to_char(day, 'YYYYMMDD')::int                         as date_key,
    day                                                   as date,
    extract(year from day)::int                           as year,
    extract(quarter from day)::int                        as quarter,
    extract(month from day)::int                          as month,
    to_char(day, 'YYYY-MM')                               as year_month,
    (array['Januar','Februar','März','April','Mai','Juni','Juli','August','September',
           'Oktober','November','Dezember'])[extract(month from day)::int] as month_name_de,
    trim(to_char(day, 'Month'))                           as month_name_en,
    extract(isoyear from day)::int                        as iso_year,
    extract(week from day)::int                           as iso_week,
    extract(isodow from day)::int                         as weekday,
    extract(isodow from day) >= 6                         as is_weekend,
    false                                                 as is_unknown
from days

union all

select -1, date '2023-12-31', null, null, null, 'unknown', 'unbekannt', 'unknown', null, null,
       null, null, true
