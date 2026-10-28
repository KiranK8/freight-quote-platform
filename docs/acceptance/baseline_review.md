# BASELINE values to review

Most expected answers of the acceptance set come from an independent source: the
reference pricer (REFERENCE, 29 rows) or the hand-check workbook (HAND, 1 row). The six
cases below could not be computed independently: their postcodes are located by an area
centre or on the exception list (the generator's postcode list only has exactly located
postcodes), or they have no price at all. Their expected values are the engine's output,
checked line by line below. **Please read each row, recalculate where you like, and write
your name into "approved by" and the date into "approved at".** Until then `pytest -m acceptance` shows a
warning (not a failure). If a value is wrong, do not approve it: tell me, and the case
becomes a bug report.

Common inputs (customer 4711, 4 Euro pallets, 1,450 kg, Avis, tail lift at delivery,
pallet exchange, insurance on 18,000 EUR): chargeable 2,400 kg (1.60 ldm x 1,500); contract
8 % discount, toll 9.5 %; diesel 11.5 % (October index 1.620); extras 15.00 + 25.00 +
4 x 4.50 + 18,000 x 0.10 % = 76.00. Zone prices per 100 kg for 2,001-2,500 kg (STD 2026):
zone 5 13.34, zone 6 14.57, zone 7 15.80.

| Case | Value | Why it is right | approved by | approved at |
|---|---|---|---|---|
| REQ-0025 | PENDING_APPROVAL, reasons POSTCODE_REVIEW_REQUIRED + POSTCODE_PLZ3_NEAR_ZONE_EDGE | 87491 Jungholz is on the exception list (always review, decision 40). It has no located place, so it is placed at its PLZ3 area centre; 811 road km is 11 km from the 800 km zone edge (15 km rule) - both reasons apply. | Kiran Kannur | 2026-10-28 |
| REQ-0025 | zone 7, 811 km, lines and gross 592.76 | Area 87 is zone 7 in the zone map (one end in the depot area). Zone 7: 15.80 x 24 = 379.20, discount 8 % = 30.34, net base 348.86, diesel 40.12, toll 33.14, extras 76.00 -> net 498.12, VAT 94.64, gross 592.76 (same as the worked example). | Kiran Kannur | 2026-10-28 |
| REQ-0025 | NO_HISTORY, margin 21.0 % | No price history for lane 20 -> 87. Cost as in the worked example (SUB1, area 8): 393.37 -> (498.12 - 393.37) / 498.12 = 21.0 %. | Kiran Kannur | 2026-10-28 |
| REQ-0026 | PENDING_APPROVAL, reason POSTCODE_PLZ3_NEAR_ZONE_EDGE | 02619 has no located place: PLZ3 area centre; 499 road km is 1 km from the 500 km edge, so the zone might be wrong. | Kiran Kannur | 2026-10-28 |
| REQ-0026 | zone 6, 499 km, gross 553.67 | Area 02 is zone 6 in the zone map. 14.57 x 24 = 349.68, discount 8 % = 27.97, net base 321.71, diesel 11.5 % = 37.00, toll 9.5 % = 30.56, extras 76.00 -> net 465.27, VAT 88.40, gross 553.67. | Kiran Kannur | 2026-10-28 |
| REQ-0026 | NO_HISTORY, margin 18.8 % | No history for lane 20 -> 02. Cost SUB2 (area 0): 14.57 x 0.78 = 11.36 per 100 kg x 24 = 272.64, diesel 31.35, toll 25.90, extras 5.00 + 18.00 + 14.00 + 10.80 -> 377.69; (465.27 - 377.69) / 465.27 = 18.8 %. | Kiran Kannur | 2026-10-28 |
| REQ-0027 | NEEDS_APPROVAL, review ON_REQUEST_PRICE + NO_TARIFF_NO_HISTORY, no quote | Customer 6373 has its own list KT-6373; zone 8 (area 79), 2,600 kg falls in 2,501-3,000 kg, the cell says "auf Anfrage" in 2026. The fallback needs history for lane 20 -> 79 band 2,500-3,000 kg: there is none, so the request cannot be priced and goes to a person. | Kiran Kannur | 2026-10-28 |
| REQ-0029 | NEEDS_APPROVAL, review OVER_TRUCK_CAPACITY, no quote | 40 Euro pallets, not stackable: 40 x 0.40 = 16.0 ldm > 13.6 ldm of one truck. The weight (12,000 kg) is below 24,000 kg, so the request passes the form checks but cannot be priced as one truck. | Kiran Kannur | 2026-10-28 |
| REQ-0030 | NEEDS_APPROVAL, review OUT_OF_SCOPE, no quote | Temperature-controlled transport is not offered (decision 79); the request goes to a person. | Kiran Kannur | 2026-10-28 |
| REQ-0031 | PENDING_APPROVAL, reason POSTCODE_PLZ2_CENTROID | 40180 is located only by its PLZ2 area centre (Düsseldorf area 40): always review (decision 78). | Kiran Kannur | 2026-10-28 |
| REQ-0031 | zone 5, 419 km, gross 514.56 | Area 40 is zone 5 in the zone map. 13.34 x 24 = 320.16, discount 8 % = 25.61, net base 294.55, diesel 33.87, toll 27.98, extras 76.00 -> net 432.40, VAT 82.16, gross 514.56. | Kiran Kannur | 2026-10-28 |
| REQ-0031 | NO_HISTORY, margin 17.3 % | No history for lane 20 -> 40. Cost SUB3 (area 4): 13.34 x 0.80 = 10.67 x 24 = 256.08, diesel 29.45, toll 24.33, extras 47.80 -> 357.66; (432.40 - 357.66) / 432.40 = 17.3 %. | Kiran Kannur | 2026-10-28 |

All 12 values in 6 cases approved by Kiran Kannur on 2026-10-28.
