# Acceptance test plan (phase 8)

The acceptance set checks the system from the outside: requests exactly as the website
sends them (contract `docs/api_contract.md`), with the login they come with and a fixed
day (clock **2026-11-02**, a Monday: earliest pickup 2026-11-03, latest 2027-01-31). It
complements the engine tests of phase 7 (unit, property and scenario tests, cross-check).

| Part | Where | Count |
|---|---|---|
| Cases | `tests/acceptance/requests/REQ-0001.json` ... `REQ-0032.json`, `cases.yaml` | 32 |
| Invalid requests | `tests/acceptance/invalid/*.json` | 16 |
| Flows | `tests/acceptance/flows/*.yaml` | 4 |
| Expected answers | `tests/acceptance/expected/quote_expected.csv` | 35 rows: 28 REFERENCE, 1 HAND, 6 BASELINE |
| Runner | `python -m tests.acceptance.runner --report`, `pytest -m acceptance` | |
| Report | `docs/reports/phase-08-acceptance.md` | |

## Sources of the expected answers
| Source | How | Cases |
|---|---|---|
| REFERENCE | `tests/acceptance/build_expected.py`: reference pricer of the synthetic data with `quote_rules=True` (decisions 72, 74, provisional diesel), measures by the documented formulas, zone/km from the phase 4 geo module on the generator's postcode list, history from `lane_history_expected.csv`, decision from the margin policy - no engine code | 1-12, 14-24, 28, 32 |
| HAND | `docs/acceptance/hand_checks.xlsx` (Excel formulas; see `hand_checks.md`); sheets REQ-0001 and REQ-0003 confirm REFERENCE cases, REQ-0013 is the source of case 13 (dedicated truck, toll table - decision 73 is not in the reference pricer) | 13 |
| BASELINE | engine output reviewed line by line, approved by the owner in `baseline_review.md`; needed where the generator has no independent data: postcodes located by an area centre or on the exception list (25, 26, 31), and requests without a price (27, 29, 30) | 25, 26, 27, 29, 30, 31 |

## Cases
| Id | Title | Login | Expected outcome | Source |
|---|---|---|---|---|
| REQ-0001 | Worked example, STANDARD | 4711 | SHOWN, gross 592.76, history WITHIN (customer) | REFERENCE |
| REQ-0002 | STANDARD + EXPRESS + FIXED_DAY | 4711 | 3 options SHOWN: 592.76 / 738.06 / 616.56 | REFERENCE |
| REQ-0003 | Worked example as guest | guest | SHOWN, 636.45, history ALL in standard-list terms, private link | REFERENCE |
| REQ-0004 | Own price list | 2250 | PENDING_APPROVAL: MARGIN_BELOW_FLOOR (10.5 %); history WITHIN in standard-list terms (decision 90); toll included | REFERENCE |
| REQ-0005 | Group price list | 4890 | SHOWN, 603.69 | REFERENCE |
| REQ-0006 | No contract | 1223 | SHOWN, 636.45 | REFERENCE |
| REQ-0007 | Stackable | 4711 | chargeable 1,500 kg, SHOWN | REFERENCE |
| REQ-0008 | 80 kg carton | 4711 | per-shipment bracket, NO_HISTORY, SHOWN | REFERENCE |
| REQ-0009 | Minimum charge | 4711 | 45.00 - 3.60 + top-up 3.60, SHOWN | REFERENCE |
| REQ-0010 | Lines without dimensions | 4711 | 8 defaults applied, chargeable 2,100 kg | REFERENCE |
| REQ-0011 | Part load 6,000 kg | 4711 | 4.00 ldm x 125.00, SHOWN | REFERENCE |
| REQ-0012 | Heavy short part load | 4711 | 1.60 ldm x 125.00, SHOWN | REFERENCE |
| REQ-0013 | Dedicated truck | guest | FTL 12t, toll 172.59 by toll table, 1,350.88 | HAND |
| REQ-0014 | ADR | 4711 | ADR 72.00 | REFERENCE |
| REQ-0015 | Sylt | 4711 | ISLAND 45.00, zone 1 | REFERENCE |
| REQ-0016 | Fehmarn | 4711 | no island surcharge (bridge) | REFERENCE |
| REQ-0017 | Both ends in depot area | 4711 | zone 1 | REFERENCE |
| REQ-0018 | Cologne -> Munich | 2622 | zone 6 by km, toll per km, fixed diesel 8 % | REFERENCE |
| REQ-0019 | Munich -> Hamburg | 4711 | SUB3 cost, both tail lifts | REFERENCE |
| REQ-0020 | Insurance minimum | 4711 | INSURANCE 10.00 | REFERENCE |
| REQ-0021 | Fixed time | 4711 | FIXED_TIME 45.00 | REFERENCE |
| REQ-0022 | Gross above limit | 4711 | PENDING_APPROVAL: GROSS_ABOVE_AUTO_LIMIT | REFERENCE |
| REQ-0023 | Thin margin | 8284 | PENDING_APPROVAL: MARGIN_BELOW_FLOOR (4.7 %) | REFERENCE |
| REQ-0024 | Above history | 2554 | PENDING_APPROVAL: HISTORY_ABOVE | REFERENCE |
| REQ-0025 | Jungholz | 4711 | PENDING_APPROVAL: POSTCODE_REVIEW_REQUIRED | BASELINE |
| REQ-0026 | PLZ3 centre near zone edge | 4711 | PENDING_APPROVAL: POSTCODE_PLZ3_NEAR_ZONE_EDGE | BASELINE |
| REQ-0027 | "auf Anfrage" | 6373 | NEEDS_APPROVAL: ON_REQUEST_PRICE, NO_TARIFF_NO_HISTORY | BASELINE |
| REQ-0028 | Pickup January 2027 | 4711 | 2027 prices, DIESEL_PROVISIONAL, 608.90 | REFERENCE |
| REQ-0029 | Over truck capacity | 4711 | NEEDS_APPROVAL: OVER_TRUCK_CAPACITY | BASELINE |
| REQ-0030 | Temperature controlled | 4711 | NEEDS_APPROVAL: OUT_OF_SCOPE | BASELINE |
| REQ-0031 | PLZ2 centre | 4711 | PENDING_APPROVAL: POSTCODE_PLZ2_CENTROID | BASELINE |
| REQ-0032 | Inactive customer | 1638 | SHOWN, CUSTOMER_INACTIVE only for analysts | REFERENCE |

**Changes against the planned list (data required them):** case 18 is sent by customer
2622 so that contract toll per km and fixed diesel are covered; case 19 adds the tail lift
at pickup (no other case had it); cases 31 (PLZ2 centre) and 32 (inactive customer) were
added because no planned case reached these codes.

**Real data behind the data-dependent cases (database queries, 2026-10-27):**
- 23: margin of customer 8284 (group list 0.96, discount 11.5 %, fixed diesel 9.5 %) is 4.7 %
  on every lane tried; delivery 30159.
- 24: all customer lane bands were priced at the band middle; 40 were outside p10-p90.
  Chosen: 2554, 21029 -> 48079, 1,300 kg: 14.23 per 100 kg above p90 14.05 (ABOVE).
  Many BELOW cases appeared at 750 kg: one history band (500-1,000 kg) covered two price
  brackets, heavier shipments of the band were cheaper per 100 kg (fixed by decision 91:
  bands = brackets from 500 kg).
- 26: first PLZ3-centre postcode within 15 km of a zone edge from 20457: 02619, 499 km.
- 27: the only "auf Anfrage" cell: KT-6373, zone 8, 2,501-3,000 kg (2026); 79098 is zone 8.
- 31: 40180 is one of 369 PLZ2-centre postcodes.

## Invalid set
| Id | Body | Field | Code |
|---|---|---|---|
| INV-01 | Sunday pickup | pickup.date | PICKUP_NOT_WORKING_DAY |
| INV-02 | Christmas Day | pickup.date | PICKUP_NOT_WORKING_DAY |
| INV-03 | pickup in the past | pickup.date | PICKUP_IN_PAST |
| INV-04 | 120 days ahead | pickup.date | PICKUP_TOO_FAR |
| INV-05 | unknown postcode 00000 | delivery.plz | POSTCODE_UNKNOWN |
| INV-06 | malformed postcode 2045 | pickup.plz | POSTCODE_INVALID |
| INV-07 | height 0 | lines[0].height_cm | DIMENSION_INVALID |
| INV-08 | 25,000 kg | lines | WEIGHT_TOO_HIGH |
| INV-09 | ADR without UN number | adr.un_numbers | ADR_NEEDS_UN_NUMBERS |
| INV-10 | insurance without goods value | goods_value_eur | INSURANCE_NEEDS_GOODS_VALUE |
| INV-11 | guest without e-mail | guest.email | GUEST_EMAIL_REQUIRED |
| INV-12 | guest with bad e-mail | guest.email | GUEST_EMAIL_INVALID |
| INV-13 | no goods line | lines | LINES_MISSING |
| INV-14 | terms not accepted | terms_accepted | TERMS_NOT_ACCEPTED |
| INV-15 | unknown packaging KISTE | lines[0].packaging | PACKAGING_UNKNOWN |
| INV-16 | customer number in the body | customer_no | FIELD_NOT_ALLOWED (also invalid against the JSON Schema) |

Every invalid request must answer HTTP 422 with the error (German and English text) and be
stored as REJECTED_INPUT with its codes (decision 82).

## Flows
| Flow | Steps | Expected |
|---|---|---|
| FLOW-01 | REQ-0002 twice | same 3 quote numbers and versions, no new rows |
| FLOW-02 | REQ-0001, then a changed request (1,900 kg, `previous_request_id`) | same quote number, version 2, version 1 WITHDRAWN |
| FLOW-03 | guest REQ-0003, open its link, open another token | own token finds the quote, other token does not |
| FLOW-04 | INV-01 | HTTP 422, `quote.rfq` REJECTED_INPUT with PICKUP_NOT_WORKING_DAY |

## Coverage matrix
"phase 7" = not reachable through the website within the 90-day window (or a setting),
covered by the named engine test.

| Item | Covered by |
|---|---|
| **Decision reasons** | |
| MARGIN_BELOW_FLOOR | REQ-0004, REQ-0023 |
| GROSS_ABOVE_AUTO_LIMIT | REQ-0022 |
| HISTORY_BELOW / HISTORY_ABOVE | REQ-0004 / REQ-0024 |
| HISTORY_FALLBACK | phase 7: every price list is valid up to 2027-12-31, beyond the 90-day window, and the only on-request lane has no history (`test_no_price_list_in_2028_uses_history_fallback`, `test_on_request_cell_gives_no_price`) |
| AUTO_QUOTE_DISABLED | phase 7: a setting, not a request (`test_margin_floor_gross_limit_and_auto_switch`) |
| POSTCODE_REVIEW_REQUIRED | REQ-0025 |
| POSTCODE_PLZ2_CENTROID | REQ-0031 |
| POSTCODE_PLZ3_NEAR_ZONE_EDGE | REQ-0026 (and REQ-0025) |
| ON_REQUEST_PRICE | REQ-0027 |
| REFERENCE_DATA_MISSING | phase 7: all reference data loaded through 2027 (`test_no_price_list_in_2028_uses_history_fallback`, unit tests) |
| **Not priced** | |
| OUT_OF_SCOPE | REQ-0030 (temperature); address abroad and blocked customer: phase 7 `test_out_of_scope` |
| OVER_TRUCK_CAPACITY | REQ-0029 |
| MULTIPLE_TARIFFS | phase 7: the data has no two lists on one level (`test_multiple_price_lists_on_one_level`) |
| NO_TARIFF_NO_HISTORY | REQ-0027 |
| **Warnings** | |
| DIESEL_PROVISIONAL | REQ-0028 |
| CUSTOMER_INACTIVE | REQ-0032 |
| WAITING_TIME_NOT_QUOTED | every priced case |
| BREAK_WEIGHT_APPLIED | phase 7: rule switched off (`test_break_weight_rule_both_ways`) |
| **Charges** | |
| BASE_FREIGHT / DISCOUNT / MIN_CHARGE | all / REQ-0001 / REQ-0009 |
| DIESEL floater / fixed | REQ-0001 / REQ-0018 |
| TOLL contract % / per km / included / catalogue % / toll table | REQ-0001 / REQ-0018 / REQ-0004 / REQ-0003, REQ-0006 / REQ-0013 |
| AVIS (15.00 / 16.00 in 2027) | REQ-0001 / REQ-0028 |
| TAIL_LIFT_PICKUP / TAIL_LIFT_DELIVERY | REQ-0019 / REQ-0001 |
| PALLET_EXCHANGE | REQ-0001 |
| ADR | REQ-0014 |
| ISLAND (ferry / bridge) | REQ-0015 / REQ-0016 |
| INSURANCE (rate / minimum) | REQ-0001 / REQ-0020 |
| EXPRESS / FIXED_DAY / FIXED_TIME | REQ-0002 / REQ-0002 / REQ-0021 |
| WAITING_TIME | never quoted (note on every quote) |
| **Service types and vehicles** | GROUPAGE REQ-0001; PART_LOAD REQ-0011, REQ-0012; FTL 12t REQ-0013; 7.5t and 40t phase 7 (`test_service_type_limits_and_vehicle`, `test_ftl_guest_toll_from_toll_table`) |
| **Service levels** | STANDARD all; EXPRESS, FIXED_DAY REQ-0002; FIXED_TIME REQ-0021 |
| **Price source** | TARIFF all priced cases; HISTORY_FALLBACK phase 7 (see above) |
| **Price list level** | STANDARD REQ-0001; CUSTOMER REQ-0004; GROUP REQ-0005; no contract REQ-0006; guest REQ-0003 |
| **History scope** | CUSTOMER REQ-0001; ALL REQ-0003, REQ-0004, REQ-0005, REQ-0006 |
| **History result** | WITHIN REQ-0001; ABOVE REQ-0024; BELOW REQ-0004; NO_HISTORY REQ-0007, REQ-0008 |
| **Zone method** | MAP_FROM_DEPOT REQ-0001; BOTH_IN_CATCHMENT REQ-0017; DISTANCE_BAND REQ-0018 |
| **Request status** | PRICED all priced; NEEDS_APPROVAL REQ-0027, 0029, 0030; REJECTED_INPUT INV-01...16, FLOW-04 |
| **Contract error codes** | the invalid set; the others (FIELD_REQUIRED, FIELD_INVALID, SCHEMA_VERSION_UNSUPPORTED, SERVICE_LEVEL_UNKNOWN, PICKUP_TOO_EARLY, DIMENSIONS_REQUIRED, DIMENSION_TOO_LARGE, FIXED_DATE_REQUIRED, CAPTCHA_REQUIRED, GUEST_NOT_ALLOWED) in `tests/unit/test_contracts.py`; REQUEST_ID_REUSED in phase 7 `test_save_example_and_same_request_twice` |
| **Defaults** | REQ-0010 (8 defaults), REQ-0001 (none: all sizes given) |
| **Idempotency, versions, guest link, rejected storage** | FLOW-01, FLOW-02, FLOW-03, FLOW-04 |

## Mutation check
`python -m tests.acceptance.mutations --report` breaks one rule at a time; every mutation
is caught (`docs/reports/phase-08-mutations.md`).
