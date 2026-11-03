# Phase 6 reconciliation with the ground truth

Written by `python scripts/reconcile_ground_truth.py` (last step of the pipeline). Compares `ref` and `silver` with `data/ground_truth` (synthetic data, phase 5). No timestamp: the file changes only when the results change; the time of every run is in `ops.run_summary`.

## Targets

| Target | Result | Status |
|---|---|---|
| Reference data 100 % | 100.00 % (2979 of 2979 rows) | met |
| Shipments >= 99.5 % (exact, or wrong but flagged) | 100.00 % (7965 exact, 35 flagged, 0 silently wrong) | met |
| Planted issues >= 95 % per type | lowest 100.00 % | met |
| False alarms <= 0.5 % | 0.00 % (0 of 13756 rows) | met |
| Price history = lane_history_expected | 100.00 % (137 of 137 lane rows) | met |
| 4711 example row n=14, 13.90 / 14.60 / 15.40 | n=14, 13.90 / 14.60 / 15.40 | met |

Customer names found in the files, by matching method: NORMALIZED_NAME 137, TYPO 26. Manual decisions in `seeds/customer_alias_manual.csv`: 0.

## Reference data

| Table | Expected | Found | Rows correct | Rate | Field differences |
|---|---|---|---|---|---|
| customer | 40 | 40 | 40 | 100.00 % | none |
| customer_contact | 36 | 36 | 36 | 100.00 % | none |
| customer_alias (names found in files) | 163 | 163 | 163 | 100.00 % | none |
| customer_contract | 70 | 70 | 70 | 100.00 % | none |
| tariff | 16 | 16 | 16 | 100.00 % | none |
| tariff_line | 1536 | 1536 | 1536 | 100.00 % | none |
| ftl_rate | 45 | 45 | 45 | 100.00 % | none |
| part_load_rate | 15 | 15 | 15 | 100.00 % | none |
| surcharge_rule | 36 | 36 | 36 | 100.00 % | none |
| diesel_index | 25 | 25 | 25 | 100.00 % | none |
| diesel_floater_band | 14 | 14 | 14 | 100.00 % | none |
| toll_rate | 50 | 50 | 50 | 100.00 % | none |
| subcontractor | 3 | 3 | 3 | 100.00 % | none |
| cost_rate (groupage) | 864 | 864 | 864 | 100.00 % | none |
| cost_rate (FTL) | 45 | 45 | 45 | 100.00 % | none |
| cost_extra | 21 | 21 | 21 | 100.00 % | none |

## Shipments

8000 shipments: 7965 exactly right in every compared field, 35 with a wrong field but flagged (WARN/ERROR, review), 0 wrong without a flag.

Compared fields: ship_date, customer_no, from_plz, to_plz, zone, service_type, service_level, packaging, pallets, actual_kg, volume_m3, ldm, chargeable_kg, base_freight, discount, net_freight, diesel, toll, extras_total, insurance, net_total, cost_total (amounts within 0.01 EUR).

| Field | Rows with a difference |
|---|---|
| actual_kg | 25 |
| to_plz | 10 |

## Planted issues

| Issue type | Planted | Caught | Rate | Status |
|---|---|---|---|---|
| BRACKET_GAP | 1 | 1 | 100.00 % | met |
| COUNTRY_PREFIX | 1 | 1 | 100.00 % | met |
| CUSTOMER_NO_TYPO | 1 | 1 | 100.00 % | met |
| DISCOUNT_IN_TABLE | 1 | 1 | 100.00 % | met |
| DUPLICATE_ROW | 1 | 1 | 100.00 % | met |
| DUPLICATE_SHIPMENT | 15 | 15 | 100.00 % | met |
| EXCEL_SERIAL_DATE | 10 | 10 | 100.00 % | met |
| INVOICE_DOUBLE_SURCHARGE | 46 | 46 | 100.00 % | met |
| INVOICE_FORGOTTEN_DISCOUNT | 44 | 44 | 100.00 % | met |
| INVOICE_MANUAL_REDUCTION | 73 | 73 | 100.00 % | met |
| LOST_LEADING_ZERO | 17 | 17 | 100.00 % | met |
| MISSING_LDM | 15 | 15 | 100.00 % | met |
| NEGATIVE_EXTRA | 10 | 10 | 100.00 % | met |
| ODD_PRICE_DOUBLE | 28 | 28 | 100.00 % | met |
| ODD_PRICE_HALF | 28 | 28 | 100.00 % | met |
| ODD_PRICE_WRONG_ZONE | 24 | 24 | 100.00 % | met |
| OVERLAPPING_VALIDITY | 1 | 1 | 100.00 % | met |
| PRICE_ON_REQUEST | 1 | 1 | 100.00 % | met |
| TRAILING_SPACE | 1 | 1 | 100.00 % | met |
| UNKNOWN_CHARGE | 10 | 10 | 100.00 % | met |
| UNKNOWN_POSTCODE | 10 | 10 | 100.00 % | met |
| VALIDITY_YEAR_ONLY | 1 | 1 | 100.00 % | met |
| WEIGHT_X10 | 15 | 15 | 100.00 % | met |
| ZERO_WEIGHT | 10 | 10 | 100.00 % | met |

Missed: none.


## False alarms

Rows flagged WARN or ERROR although the source row has no planted issue.

| Entity | Rows | False alarms | Rate | Examples |
|---|---|---|---|---|
| shipment | 8000 | 0 | 0.00 % | - |
| customer_source | 67 | 0 | 0.00 % | - |
| contract | 70 | 0 | 0.00 % | - |
| tariff_line | 1536 | 0 | 0.00 % | - |
| invoice | 4083 | 0 | 0.00 % | - |

## Invoices

| Difference | Planted | Found (reason guess) |
|---|---|---|
| FORGOTTEN_DISCOUNT | 44 | 44 |
| DOUBLE_SURCHARGE | 46 | 46 |
| MANUAL_REDUCTION | 73 | 73 |
| UNEXPLAINED | 0 | 0 |
| total | 163 | 163 |

## Price history

`ref.lane_price_history` vs `lane_history_expected.csv`: 137 expected lane rows, 137 found, 137 identical (n, p10, median, p90, list p10/median/p90, measure, window).
The generator was aligned to the pipeline's rule (decision 63): clean shipments only, no per-shipment prices, outliers beyond 3 x MAD removed, FTL per road km.


**4711 example row:** scope CUSTOMER, 20 -> 80, GROUPAGE, KG_2500, n = 14, p10 13.90, median 14.60, p90 15.40, window 2025-11-01 to 2026-11-01 (exclusive).

## Review queue (open items)

| Entity | Reason | Open |
|---|---|---|
| CONTRACT | CUSTOMER_NO_MISMATCH | 1 |
| CONTRACT | LOW_CONFIDENCE_DISCOUNT_TABLE | 1 |
| CONTRACT | LOW_CONFIDENCE_VALIDITY_YEAR_ONLY | 1 |
| INVOICE | INVOICE_DOUBLE_SURCHARGE | 46 |
| INVOICE | INVOICE_FORGOTTEN_DISCOUNT | 44 |
| INVOICE | INVOICE_MANUAL_REDUCTION | 73 |
| QUOTE | PENDING_APPROVAL | 1 |
| RFQ | OVER_TRUCK_CAPACITY | 2 |
| SHIPMENT | CHARGE_UNKNOWN | 10 |
| SHIPMENT | TO_PLZ_UNKNOWN | 10 |
| SHIPMENT | WEIGHT_IMPLAUSIBLE | 15 |
| SHIPMENT | WEIGHT_ZERO | 10 |
| TARIFF | VALIDITY_OVERLAP_ADJUSTED | 1 |
| | resolved so far | 35 |
