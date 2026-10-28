# Hand checks: how to read hand_checks.xlsx

`docs/acceptance/hand_checks.xlsx` recalculates three quotes step by step with Excel
formulas, so you can follow every number and recalculate it yourself. It is written by
`python -m tests.acceptance.build_hand_checks` from the reference tables; the test
`test_hand_check_workbook_formulas_all_ok` calculates every formula and checks that every
check cell says OK.

| Sheet | Case | What it shows |
|---|---|---|
| REQ-0001 | worked example, customer 4711 | groupage with contract discount, contract toll, extras, insurance, cost, margin, customer history band |
| REQ-0003 | the same as guest | no discount, catalogue toll, history band of all customers in standard-list terms (standard list: factor 1) |
| REQ-0013 | dedicated truck as guest | vehicle choice, road km, FTL rate, toll from the toll table, cost per km |

## Columns
| Column | Content |
|---|---|
| A | the step or input in words |
| B | the input value (white) or the **formula** (blue cells); click a blue cell to see the formula |
| C | where the input comes from: table and row (e.g. `ref.tariff_line STD-20260101/7/2000 (cell I19)`), or the step number of docs/pricing_rules.md |
| D | the engine's value for this step (copied when the workbook was written) |
| E | `OK` if B and D agree (to the cent), else `DIFF` |

Excel's `ROUND` rounds half away from zero, which for positive amounts is the same as the
engine's half-up rounding. If you change an input in column B, every formula below follows
and column E shows which results would differ from the engine.

## Doing the three checks with a calculator
Round every money result to cents (third decimal 5 or more: round up) before you use it in
the next step.

**REQ-0001 (customer 4711)**
1. Volume 1.2 x 0.8 x 1.5 x 4 = 5.760 m³ -> x 250 = 1,440 kg. Loading metres 1.2 x 0.8 / 2.4 x 4 = 1.60 -> x 1,500 = 2,400 kg. Actual 1,450 kg. Highest: 2,400 kg (already a multiple of 100).
2. Base: 2,400 / 100 x 15.80 = 379.20.
3. Discount 8 %: 379.20 x 0.08 = 30.336 -> 30.34. Net base 348.86 (above the 45.00 minimum).
4. Diesel 11.5 %: 348.86 x 0.115 = 40.1189 -> 40.12. Toll 9.5 %: 33.1417 -> 33.14.
5. Extras: Avis 15.00, tail lift 25.00, pallets 4 x 4.50 = 18.00, insurance 18,000 x 0.001 = 18.00.
6. Net 348.86 + 40.12 + 33.14 + 15 + 25 + 18 + 18 = 498.12. VAT 498.12 x 0.19 = 94.6428 -> 94.64. Gross 592.76.
7. Cost: 24 x 11.90 = 285.60; diesel 32.84; toll 27.13; 5.00 + 18.00 + 14.00 + 10.80 -> 393.37. Margin (498.12 - 393.37) / 498.12 = 21.0 %.
8. History: 348.86 / 24 = 14.54, between 13.90 and 15.40 -> WITHIN.

**REQ-0003 (guest)**: as above without discount: net base 379.20; diesel 43.61; toll
(catalogue 9.5 %) 36.02; extras 76.00; net 534.83; VAT 101.62; gross 636.45; cost 393.37;
margin 26.4 %; history: 379.20 / 24 = 15.80 against the all-customer list band
14.96-16.74 -> WITHIN.

**REQ-0013 (dedicated truck, guest)**
1. 10 pallets: 4.00 ldm -> 6,000 kg; actual 5,000 kg. Smallest truck: 7.5 t carries 2,500 kg (too small), 12 t carries 5,000 kg and 7.2 ldm -> **12t**.
2. Road km: 611.250 x 1.25 = 764.06 -> 764 km.
3. Base: 764 x 1.13 = 863.32 (above the 320.00 minimum).
4. Diesel 11.5 %: 99.28. Toll: 764 x 0.9 x 25.10 / 100 = 172.5876 -> 172.59.
5. Net 1,135.19; VAT 215.69; gross 1,350.88.
6. Cost: 764 x 0.85 = 649.40; diesel 74.68; toll (catalogue 9.5 %) 61.69 -> 785.77. Margin 30.8 %.
