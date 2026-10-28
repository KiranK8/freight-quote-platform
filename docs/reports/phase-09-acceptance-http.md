# Phase 9 acceptance test report (HTTP)

Written by `python -m tests.acceptance.runner --driver http --base-url ... --report`
(HttpDriver against the running API container on freight_test, API_FIXED_TODAY
2026-11-02; requests are committed in freight_test). Same cases and expected answers
as phase 8.

Result: **52 of 52 passed** (32 cases, 16 invalid requests, 4 flows).

## Cases

| Case | Purpose | Expected | Actual | Pass | Source of expected |
|---|---|---|---|---|---|
| REQ-0001 | The reference example end to end through the contract | SHOWN, net 498.12, gross 592.76, history WITHIN (customer band) | STANDARD SHOWN gross 592.76 | yes | REFERENCE |
| REQ-0002 | Three options from one request, each its own quote | 3 options SHOWN, gross 592.76 / 738.06 / 616.56 | STANDARD SHOWN gross 592.76; EXPRESS SHOWN gross 738.06; FIXED_DAY SHOWN gross 616.56 | yes | REFERENCE |
| REQ-0003 | Guest gets the standard list without contract, catalogue toll, private link | SHOWN, gross 636.45, history ALL compared before discount, guest link | STANDARD SHOWN gross 636.45 | yes | REFERENCE |
| REQ-0004 | Own list KT-2250, contract with toll included, no discount | PENDING_APPROVAL only for the margin (10.5 % < 12 %: own list 14 % below standard and toll included); history WITHIN in standard-list terms (decision 90), no toll line | STANDARD PENDING_APPROVAL gross 523.21, MARGIN_BELOW_FLOOR | yes | REFERENCE |
| REQ-0005 | Group list GRP-RETAIL_PARTNERS with 2.5 % discount and toll 10 % | SHOWN, gross 603.69 | STANDARD SHOWN gross 603.69 | yes | REFERENCE |
| REQ-0006 | Standard list, no discount, floater, catalogue toll | SHOWN, gross 636.45 (same as a guest) | STANDARD SHOWN gross 636.45 | yes | REFERENCE |
| REQ-0007 | Stackable halves the loading metres; chargeable from actual weight | chargeable 1500 kg, SHOWN | STANDARD SHOWN gross 482.88 | yes | REFERENCE |
| REQ-0008 | Up to 100 kg the bracket price per shipment applies; no history | chargeable 80 kg, base 52.00 x zone factor, NO_HISTORY, SHOWN | STANDARD SHOWN gross 123.99 | yes | REFERENCE |
| REQ-0009 | 20 kg in zone 1 - discount, then top-up to the 45.00 minimum (decision 72) | BASE 45.00, DISCOUNT -3.60, MIN_CHARGE 3.60, SHOWN | STANDARD SHOWN gross 64.81 | yes | REFERENCE |
| REQ-0010 | Length, width and height from the packaging type, listed in defaults_applied | 8 defaults applied (length, width, height, stackable of both lines), chargeable 2100 kg, SHOWN | STANDARD SHOWN gross 439.54 | yes | REFERENCE |
| REQ-0011 | Above 3,000 kg - price per loading metre and distance band | PART_LOAD, 4.00 ldm x 125.00 = 500.00, SHOWN | STANDARD SHOWN gross 662.35 | yes | REFERENCE |
| REQ-0012 | 4,000 kg on 1.6 ldm is a part load by weight | PART_LOAD, 1.60 ldm x 125.00 = 200.00, SHOWN | STANDARD SHOWN gross 264.94 | yes | REFERENCE |
| REQ-0013 | Whole truck, smallest vehicle that fits (12t), toll from the toll table (decision 73) | FTL 12t, 764 km x 1.13 = 863.32, toll 764 x 0.9 x 25.10 ct = 172.59, gross 1350.88 | STANDARD SHOWN gross 1350.88 | yes | HAND |
| REQ-0014 | ADR surcharge per 100 kg chargeable | ADR 72.00, SHOWN | STANDARD SHOWN gross 678.44 | yes | REFERENCE |
| REQ-0015 | Island with ferry - island surcharge | ISLAND 45.00, zone 1 (both in depot area), SHOWN | STANDARD SHOWN gross 423.13 | yes | REFERENCE |
| REQ-0016 | Island reached by bridge - no island surcharge | no ISLAND line, zone 1, SHOWN | STANDARD SHOWN gross 369.58 | yes | REFERENCE |
| REQ-0017 | Relation rule - both ends in PLZ2 20-25 give zone 1 | zone 1, SHOWN | STANDARD SHOWN gross 369.58 | yes | REFERENCE |
| REQ-0018 | Neither end in the depot area - zone by road km; contract toll EUR/km, fixed diesel 8 % | zone 6 (570 km), toll 0.047 x 570, diesel 8 %, SHOWN | STANDARD SHOWN gross 533.54 | yes | REFERENCE |
| REQ-0019 | Inbound lane, subcontractor of the delivery area (SUB3), both tail lifts | zone 7 from the zone map, TAIL_LIFT_PICKUP and _DELIVERY, SHOWN | STANDARD SHOWN gross 622.51 | yes | REFERENCE |
| REQ-0020 | 0.10 % of 5,000 EUR = 5.00 is below the 10.00 minimum | INSURANCE 10.00, SHOWN | STANDARD SHOWN gross 583.24 | yes | REFERENCE |
| REQ-0021 | FIXED_TIME option with date and time | FIXED_TIME 45.00 in the second option, both SHOWN | STANDARD SHOWN gross 592.76; FIXED_TIME SHOWN gross 646.31 | yes | REFERENCE |
| REQ-0022 | Goods value 4,000,000 EUR - insurance 4,000.00 - gross above 5,000 | PENDING_APPROVAL with GROSS_ABOVE_AUTO_LIMIT, no amounts for the customer | STANDARD PENDING_APPROVAL gross 5331.34, GROSS_ABOVE_AUTO_LIMIT | yes | REFERENCE |
| REQ-0023 | Group list, high discount and fixed diesel below the floater - margin 4.7 % | PENDING_APPROVAL with MARGIN_BELOW_FLOOR | STANDARD PENDING_APPROVAL gross 285.14, MARGIN_BELOW_FLOOR | yes | REFERENCE |
| REQ-0024 | Lane 21 -> 48, 1,300 kg - 14.23 per 100 kg above p90 14.05 of the customer's band | PENDING_APPROVAL with HISTORY_ABOVE | STANDARD PENDING_APPROVAL gross 264.20, HISTORY_ABOVE | yes | REFERENCE |
| REQ-0025 | Postcode on the exception list - always manual review | PENDING_APPROVAL with POSTCODE_REVIEW_REQUIRED (and PLZ3 near zone edge) | STANDARD PENDING_APPROVAL gross 592.76, POSTCODE_PLZ3_NEAR_ZONE_EDGE/POSTCODE_REVIEW_REQUIRED | yes | BASELINE |
| REQ-0026 | Located by its PLZ3 area centre, 499 km is 1 km from the 500 km edge | PENDING_APPROVAL with POSTCODE_PLZ3_NEAR_ZONE_EDGE | STANDARD PENDING_APPROVAL gross 553.67, POSTCODE_PLZ3_NEAR_ZONE_EDGE | yes | BASELINE |
| REQ-0027 | Cell on request and no history for the lane - not priced | NEEDS_APPROVAL, review ON_REQUEST_PRICE and NO_TARIFF_NO_HISTORY | NEEDS_APPROVAL (RFQ:NO_TARIFF_NO_HISTORY/ON_REQUEST_PRICE) | yes | BASELINE |
| REQ-0028 | 2027 price list, contract and surcharges; diesel index not yet published | STD-20270101, RV-2027-4711, AVIS 16.00, gross 608.90, DIESEL_PROVISIONAL, SHOWN | STANDARD SHOWN gross 608.90 | yes | REFERENCE |
| REQ-0029 | 40 pallets not stackable = 16 ldm > 13.6 - not priced | NEEDS_APPROVAL, review OVER_TRUCK_CAPACITY | NEEDS_APPROVAL (RFQ:OVER_TRUCK_CAPACITY) | yes | BASELINE |
| REQ-0030 | Not offered - not priced | NEEDS_APPROVAL, review OUT_OF_SCOPE | NEEDS_APPROVAL (RFQ:OUT_OF_SCOPE) | yes | BASELINE |
| REQ-0031 | Postcode located only by its PLZ2 area centre - always review (added for coverage) | PENDING_APPROVAL with POSTCODE_PLZ2_CENTROID | STANDARD PENDING_APPROVAL gross 514.56, POSTCODE_PLZ2_CENTROID | yes | BASELINE |
| REQ-0032 | Priced like a customer without contract, warning only for analysts (added for coverage) | SHOWN, gross 636.45, CUSTOMER_INACTIVE in the analyst view only | STANDARD SHOWN gross 636.45 | yes | REFERENCE |

## Invalid requests

| Id | File | Expected error | Actual | Pass |
|---|---|---|---|---|
| INV-01 | INV-01-sunday.json | pickup.date: PICKUP_NOT_WORKING_DAY | HTTP 422: pickup.date: PICKUP_NOT_WORKING_DAY | yes |
| INV-02 | INV-02-holiday.json | pickup.date: PICKUP_NOT_WORKING_DAY | HTTP 422: pickup.date: PICKUP_NOT_WORKING_DAY | yes |
| INV-03 | INV-03-past.json | pickup.date: PICKUP_IN_PAST | HTTP 422: pickup.date: PICKUP_IN_PAST | yes |
| INV-04 | INV-04-120-days.json | pickup.date: PICKUP_TOO_FAR | HTTP 422: pickup.date: PICKUP_TOO_FAR | yes |
| INV-05 | INV-05-unknown-plz.json | delivery.plz: POSTCODE_UNKNOWN | HTTP 422: delivery.plz: POSTCODE_UNKNOWN | yes |
| INV-06 | INV-06-malformed-plz.json | pickup.plz: POSTCODE_INVALID | HTTP 422: pickup.plz: POSTCODE_INVALID | yes |
| INV-07 | INV-07-height-0.json | lines[0].height_cm: DIMENSION_INVALID | HTTP 422: lines[0].height_cm: DIMENSION_INVALID | yes |
| INV-08 | INV-08-25000-kg.json | lines: WEIGHT_TOO_HIGH | HTTP 422: lines: WEIGHT_TOO_HIGH | yes |
| INV-09 | INV-09-adr-no-un.json | adr.un_numbers: ADR_NEEDS_UN_NUMBERS | HTTP 422: adr.un_numbers: ADR_NEEDS_UN_NUMBERS | yes |
| INV-10 | INV-10-insurance-no-value.json | goods_value_eur: INSURANCE_NEEDS_GOODS_VALUE | HTTP 422: goods_value_eur: INSURANCE_NEEDS_GOODS_VALUE | yes |
| INV-11 | INV-11-guest-no-email.json | guest.email: GUEST_EMAIL_REQUIRED | HTTP 422: guest.email: GUEST_EMAIL_REQUIRED | yes |
| INV-12 | INV-12-guest-bad-email.json | guest.email: GUEST_EMAIL_INVALID | HTTP 422: guest.email: GUEST_EMAIL_INVALID | yes |
| INV-13 | INV-13-no-lines.json | lines: LINES_MISSING | HTTP 422: lines: LINES_MISSING | yes |
| INV-14 | INV-14-terms.json | terms_accepted: TERMS_NOT_ACCEPTED | HTTP 422: terms_accepted: TERMS_NOT_ACCEPTED | yes |
| INV-15 | INV-15-packaging.json | lines[0].packaging: PACKAGING_UNKNOWN | HTTP 422: lines[0].packaging: PACKAGING_UNKNOWN | yes |
| INV-16 | INV-16-customer-in-body.json | customer_no: FIELD_NOT_ALLOWED | HTTP 422: customer_no: FIELD_NOT_ALLOWED | yes |

## Flows

| Flow | Title | Steps | Pass |
|---|---|---|---|
| FLOW-01-same-request-twice | Same request twice | 1: HTTP 200, quotes [('Q-2026-000098', 1), ('Q-2026-000099', 1), ('Q-2026-000100', 1)]; 2: HTTP 200, quotes [('Q-2026-000098', 1), ('Q-2026-000099', 1), ('Q-2026-000100', 1)] | yes |
| FLOW-02-changed-request | Changed request gets version 2 | 1: HTTP 200, quotes [('Q-2026-000097', 1)]; 2: HTTP 200, quotes [('Q-2026-000097', 2)] | yes |
| FLOW-03-guest-link | Guest link works only with its own token | 1: HTTP 200, quotes [('Q-2026-000101', 1)]; 2: link found; 3: link not found | yes |
| FLOW-04-rejected-request-stored | Rejected request is stored | 1: HTTP 422 | yes |
