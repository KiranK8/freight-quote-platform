# Phase 7 study notes: the pricing engine

## The big picture
Phase 7 builds the part that turns a freight request into prices. It reads the trusted
reference data of phase 6 (price lists, contracts, surcharges, diesel, toll, costs,
price history) and the geography of phase 4, and answers: what does this shipment cost,
is the price safe to show to the customer, and why.

```
request (JSON) --> 16 steps (pure functions) --> options: STANDARD / EXPRESS / FIXED_DAY
                       ^                              |  lines, net, VAT, gross, cost,
        snapshot of every ref row                     |  margin, history, decision, trace
        valid on the pickup date                      v
                                         store: bronze + quote.* + review queue
```

Example used throughout: customer **4711**, 4 Euro pallets 120 x 80 x 150 cm, 1,450 kg,
not stackable, **20457 Hamburg -> 80331 München**, pickup **Tuesday 2026-11-10**, Avis,
tail lift at delivery, pallet exchange, insurance on 18,000 EUR goods value.
Result: **498.12 net, 94.64 VAT, 592.76 gross, cost 393.37, margin 21.0 %, SHOWN.**

## Concepts in simple words
| Concept | Meaning |
|---|---|
| Price date | The day whose prices count: the **pickup date**. Every rule and price is looked up "valid on that day". |
| Snapshot | A read-only copy of every reference row valid on the price date, read once from the database. |
| Pure function | A function that only uses its inputs and changes nothing outside: same input, same output, every time. All 16 steps are pure functions of request + snapshot. |
| Calculation trace | The engine's notebook: for every step the inputs, the ids of the rows used (price list line `STD-20260101/7/2000`, surcharge `AVIS-20260101`, contract `RV-2026-4711`) and the result. Stored with the quote. |
| Recompute | Price the stored request again with the snapshot rows stored in the trace; the result must be identical. Proves a quote can always be explained. |
| Option | One service level (STANDARD, EXPRESS, FIXED_DAY, FIXED_TIME) priced from the same shipment; each option becomes its own quote. |
| Decision | SHOWN (the customer sees the price at once) or PENDING_APPROVAL (a person checks it first), with every reason. |
| Review queue | `ops.review_queue`: work list for people. The engine adds quotes waiting for approval and requests it could not price. |
| Idempotent save | Saving the same request twice writes nothing the second time (a double click must not create two quotes). |
| Version | A changed request keeps the quote numbers; the new prices become version 2, version 1 stays for the record. |
| Golden test | One fully known example (the worked example) checked line by line against the ground truth. |
| Property test | The test tool generates hundreds of random requests and checks rules that must always hold (gross = net + VAT). |
| Cross-check | Re-price 7,825 historical shipments with the engine and with the independent reference pricer of phase 5 and compare every line. |

## How the API and the website will use the engine (phases 9-10)
- **Phase 9 (API):** the website sends the request as JSON. The API calls
  `parse_request()` (input errors go straight back with codes and field names), then
  `engine.prepare()` (cached snapshot + geography) and `engine.price()`, then
  `store.save()`. It answers with the options: for SHOWN quotes the prices, for
  PENDING_APPROVAL quotes "we will get back to you". Snapshots stay in memory per pickup
  date; after a rule load or pipeline run the cache is cleared.
- **Phase 10 (website):** shows the options and the quote lines exactly as the API sends
  them. The browser never calculates a price (project rule); it only displays.
- **Phase 11:** logins link a web user to a customer number, so the contract prices apply;
  guests get the standard list and a secret `public_token` for their download link.

## Step 1: prerequisites
**What and why.** Before writing code: is phase 6 merged, is the database healthy, does
the pipeline still succeed, and do we know every input of the example?
**Result.** Branch `phase-07-pricing-engine`, migrations V001-V017, last pipeline run
SUCCESS, generator manifest OK, 232 tests passed. The example's rows:

| Input | Row | Value |
|---|---|---|
| Contract | RV-2026-4711 | 8 % discount, diesel FLOATER, toll PERCENT 9.5, 30 days |
| Price list | STD-20260101/7/2000 (cell I19) | zone 7, 2,000-2,500 kg: 15.80 per 100 kg; minimum 45.00 |
| Surcharges | 2026 catalogue | AVIS 15, TAIL_LIFT_DELIVERY 25, PALLET_EXCHANGE 4.50 per pallet, INSURANCE 0.10 % min 10, TOLL 9.5 %, EXPRESS 35 % |
| Diesel | October 2026 | 1.620 EUR/l -> band 1.600-1.650 = 11.5 % |
| Cost | SUB1 zone 7 2,000-2,500 kg | 11.90 per 100 kg; extras AVIS 5, tail lift 18, pallet 3.50, insurance 0.06 % |
| History | 4711, 20 -> 80, GROUPAGE, KG_2500 | n 14, 13.90 / 14.60 / 15.40 |

**What could go wrong:** a missing row (e.g. no diesel month) would surface later as
`REFERENCE_DATA_MISSING`; that is why we looked first.

## Step 2: the rules on paper first (`docs/pricing_rules.md`)
**What and why.** Every formula, rounding rule, reason code and the worked example by hand
were written before any code, so the code can be checked against a document.
**New rules** (through the normal process: YAML -> validation -> dry-run -> load):
`BREAK_WEIGHT_ENABLED` 0, `VEHICLE_7_5T_MAX_KG/_LDM`, `VEHICLE_12T_MAX_KG/_LDM`,
`TOLL_KM_SHARE` 0.9, `TOLL_CO2_CLASS` 1, `REVIEW_ZONE_EDGE_KM` 15, `PART_LOAD_COST_FACTOR`
1.15, `MAX_LENGTH_CM` 1360, `MAX_WIDTH_CM` 245, `MAX_HEIGHT_CM` 270, `MAX_UNIT_WEIGHT_KG`
10,000. The first load failed: the database refused the value 0 (`CHECK value > 0` from
phase 2). Migration **V018** allows 0; the load then wrote 13 rows, a second load nothing.
**History for all customers.** A guest pays the list price; past shipments of other
customers were discounted. Comparing them would call normal guest prices "too high".
So `ref.lane_price_history` got `list_p10 / list_median / list_p90`: the same shipments,
measured **before** discount (net base / (1 - discount share)). The 4711 row is unchanged
(13.90 / 14.60 / 15.40); its list band is 14.96 / 15.87 / 16.74. The generator's expected
history and the reconciliation got the same columns: 158 of 158 rows identical.
**Seed `vehicle_toll_class`** links truck sizes to toll table classes.
**Decisions that change earlier ones** (flagged for review): minimum charge after the
discount (72), full-truck toll from the toll table (73), own/group price list also before
the contract starts (74).

## Step 3: models (`pricing_engine/models.py`)
**What and why.** Pydantic models describe exactly what a request may contain and what a
result looks like. Wrong input is caught at the door with a code, e.g. height 0 ->
`DIMENSION_INVALID`, ADR class without UN number -> `ADR_NEEDS_UN_NUMBERS`, insurance
without goods value -> `INSURANCE_NEEDS_GOODS_VALUE`, neither customer nor guest ->
`CONTACT_MISSING`. Checks needing rules or dates (size limits, holidays) are in
`validation.py`: pickup in the past -> `PICKUP_IN_PAST`; Saturday or a public holiday of
the pickup's federal state (Buß- und Bettag only in Saxony) -> `PICKUP_NOT_WORKING_DAY`.

## Step 4: reference snapshot (`pricing_engine/reference.py`)
**What and why.** `load_snapshot(conn, price_date)` runs about 25 queries as `api_user`
and keeps the rows in frozen dataclasses (they cannot be changed by accident).
`load_geography()` adds postcodes, road km and zone with the phase 4 geo module.
`snapshot_builder()` makes a small fake snapshot with the example's rows for unit tests.
`to_json` / `from_json` turn a snapshot into JSON and back (needed for the trace).
**Verify:** loading takes about 70 ms; a warm (cached) snapshot is reused.

## Step 5: the steps, one module per area
The worked example through the 16 steps:

| # | Module | Calculation | Result |
|---|---|---|---|
| 1 | validation | sizes within limits, Tuesday, no holiday in Hamburg | valid |
| 2 | reference | price date 2026-11-10 | snapshot |
| 3 | measure | 1.2 x 0.8 x 1.5 x 4 = 5.760 m³ -> 1,440 kg; 1.2 x 0.8 / 2.4 x 4 = 1.60 ldm -> 2,400 kg; actual 1,450 | **2,400 kg** |
| 4 | service_type | 2,400 <= 3,000 kg and 1.60 <= 6 ldm | **GROUPAGE** |
| 5 | location | 764 road km; area 80 in the zone map | **zone 7**, no review |
| 6 | tariff | contract RV-2026-4711; no own or group list | **STD-20260101** |
| 7 | base | 15.80 x 24 | **379.20** |
| 8 | discount | 8 % = 30.336 -> 30.34; 348.86 >= 45.00 | net base **348.86** |
| 9 | surcharges | Avis 15.00, tail lift 25.00, 4 x 4.50 = 18.00, 18,000 x 0.10 % = 18.00 | **76.00** |
| 10 | diesel | 348.86 x 11.5 % = 40.1189 | **40.12** |
| 11 | toll | 348.86 x 9.5 % = 33.1417 | **33.14** |
| 12 | totals | sum of lines; 498.12 x 19 % = 94.6428 | **498.12 / 94.64 / 592.76** |
| 13 | cost | 285.60 + 32.84 + 27.13 + 5.00 + 18.00 + 14.00 + 10.80 | **393.37** |
| 14 | totals | (498.12 - 393.37) / 498.12 | **21.03 %** (shown 21.0) |
| 15 | history | 348.86 / 24 = 14.536 between 13.90 and 15.40 | **WITHIN** |
| 16 | decision | all six conditions met | **SHOWN** |

**How rounding works.** Every line is rounded half-up to cents when it is created
(30.336 -> 30.34). A percentage is taken of the *rounded* amount it refers to (diesel of
348.86, not of 348.864). The totals are sums of rounded lines, so the lines always add up.
VAT is calculated once on the sum (rounding VAT per line would give 94.65, one cent too
much). Margin and price per 100 kg are compared unrounded and only shown rounded.

**Edge cases tested:** 2,000 kg is in the 1,500-2,000 bracket, 2,001 kg is rounded to
2,100 and lands in 2,000-2,500; 100 km is zone 1, 101 km zone 2; 30 kg of a discounted
customer is topped up to the 45.00 minimum; up to 100 kg the bracket price is per
shipment; stackable pallets halve the loading metres; 0 % discount has no line; 5,000 EUR
goods value gives the 10.00 insurance minimum; pickup and delivery on islands give two
island surcharges (2 x 45.00).

## Step 6: engine, options, trace, CLI (`engine.py`, `trace.py`, `cli.py`)
**What and why.** `price()` runs the steps in order; steps 1-8 are shared, 9-16 run per
service level. The example with EXPRESS and FIXED_DAY gives 592.76 / 738.06 / 616.56 gross
(express = 35 % of the net base = 122.10). The trace holds every step; `recompute()` gave
an identical result.
**Explaining a quote from its trace:**

```
> python -m pricing_engine.cli explain Q-2026-000088
Q-2026-000088 version 1, STANDARD: net 498.12, gross 592.76, SHOWN
Step 3: volume 5.760 m3 (1440.0 kg), 1.60 ldm (2400.0 kg), actual 1450 kg -> chargeable 2400 kg
Step 5: 20457 -> 80331: 764 road km, zone 7 (MAP_FROM_DEPOT), island ends 0; review: none.
Step 6: customer 4711, contract RV-2026-4711, price list STD-20260101 (STANDARD).
Step 7: base freight 379.20 = 15.8000 x 24 100 kg (source STD-20260101/7/2000, TARIFF).
Step 8: discount 30.34, minimum top-up - -> net base 348.86.
Step 10: diesel 11.50 % (FLOATER 2026-10 1.620 -> 1.600-1.650).
...
Step 16 [STANDARD]: SHOWN (all checks passed).
Recalculated from the trace: identical (498.12 net).
```

Read it from top to bottom: each line names the rule row it used, so you can look it up
in `ref` and repeat the calculation with a calculator.

## Step 7: saving (`store.py`, migration V019)
**What and why.** One transaction: if anything fails, nothing is saved. Order: raw
request in bronze, `quote.rfq` and its lines, one quote per option with lines, a SHOWN
event, review items. **V019** was needed because the phase 2 tables assumed a web login
for every request (not true before phase 11), one service level per request, German
addresses only, and "valid until >= price date" (wrong now that the price date is the
pickup date: a quote issued today for a pickup in three weeks is valid for 14 days).
**Verify:** the example saved as Q-2026-000088/89/90 (numbers continue after the test
runs of phase 2; gaps are allowed, decision 20); saving again printed "Already saved".
**What could go wrong:** `api_user` may only *insert* into the review queue. The first
version used `INSERT ... ON CONFLICT DO NOTHING`, which needs read permission; PostgreSQL
refused it ("permission denied for table review_queue"). Plain INSERT is safe because a
new quote id cannot be in the queue yet.

## Step 8: tests
| Kind | Count | Highlights |
|---|---|---|
| Unit (fake snapshot) | 46 | every step, edge cases, holidays, toll modes, break weight on/off |
| Property (Hypothesis) | 2 x 200 cases | chargeable >= actual, monotonic; net = sum; gross = net + VAT; 2 decimals; repeatable |
| Scenarios (real data) | 33 | golden example vs ground truth, guest, part load, FTL toll, Sylt, Jungholz, own and group lists, 2027 fallback, store, recompute, speed |
| Cross-check | 1 (7,825 shipments) | engine vs reference pricer, 0 unexplained differences |

**Cross-check result:** discount, insurance and every cost line 100 % identical; the
other lines differ only where phase 7 changed a rule on purpose: 1 shipment (minimum after
discount), 80 shipments (full-truck toll from the toll table; 70 of them in 2025, when no
toll table exists, so the engine sends them to review), 96 shipments (own or group list
before the contract). Report: `docs/reports/phase-07-crosscheck.md`.
**Errors met while testing (and which side was wrong):**
- Two unit tests expected wrong numbers (6 ldm counts as 9,000 kg; 0.1566 x 764 =
  119.64): the tests were wrong.
- The parcel scenarios first used cartons with too much floor space: a carton's loading
  metres made it heavier than 100 kg; the test input was wrong, the engine right.
- The cross-check first rejected history shipments: on regional holidays (the generator
  only knew nationwide ones), from a customer blocked *today*, and packed as one 24 t
  package. History is re-priced with `check_pickup_date=False`, customers as active and
  packages of at most 1,000 kg: the harness was wrong, not the prices.

**Speed:** about 25 ms per request with a warm snapshot (limit 200 ms).

## Step 9: documentation and handover
`docs/pricing_engine.md` (architecture, diagram, CLI, trace, adding a surcharge),
`docs/pricing_rules.md`, decisions 72-81, open questions for pricing, operations, sales and
management, data dictionary (V018, V019, new columns and seed), runbook, README, phases.

## The decision, once more
SHOWN needs all of: margin >= floor (12 % groupage), gross <= 5,000 EUR, history WITHIN or
NO_HISTORY, price from a price list, automatic quotes on, no review reason (postcode,
on-request price, missing reference data). Anything else: PENDING_APPROVAL with **every**
reason, so the approver sees the whole picture at once. Requests the engine cannot price
at all (temperature control, outside Germany, blocked customer, more than one truck, two
price lists, no price and no history) get no quote; the request is NEEDS_APPROVAL with a
review item.

## Commands of phase 7
| Task | Command |
|---|---|
| Price a request | `python -m pricing_engine.cli price pricing_engine\examples\request_4711.json` |
| Price and save | `... price <file> --save` |
| Explain a saved quote | `python -m pricing_engine.cli explain Q-2026-000088` |
| Cross-check with the history | `python scripts\crosscheck_pricing.py` |
| Unit and property tests | `pytest tests\unit` |
| Database tests | `pytest -m db` |
| Load new rules | `python scripts\load_business_rules.py --dry-run`, then without `--dry-run` |

## 10 questions to answer about phase 7
1. Why is the price date the pickup date and not today? *(The shipment is carried on that
   day; diesel, toll and price list of that day apply.)*
2. Why does the engine not read the database inside the steps? *(Pure functions: same
   result every time, fast unit tests, recalculable from the trace.)*
3. Where does 40.12 come from? *(348.86 x 11.5 %; 11.5 % = band 1.600-1.650 of the October
   index 1.620; 40.1189 rounded half-up.)*
4. Why is VAT 94.64 and not 94.65? *(VAT is calculated once on 498.12, not per line.)*
5. When does a customer get the minimum charge top-up? *(When base minus discount is below
   the price list minimum, decision 72.)*
6. What is compared in the history check for a guest? *(The price before discount with the
   list-equivalent band of all customers.)*
7. What happens to a pickup in 2027? *(No price list is valid: base from the history median,
   HISTORY_FALLBACK, always review; or NEEDS_APPROVAL without history.)*
8. Why can saving the same request twice not create two quotes? *(The request id is unique;
   the same body returns the saved quotes, another body is refused.)*
9. What does `explain` prove? *(That the stored quote can be recalculated from its trace and
   gives the same amounts.)*
10. Which three rules differ from the reference pricer, and why is that not an error?
    *(Minimum after discount, full-truck toll from the toll table, own/group list before the
    contract: rules decided in phase 7; the history was priced under the old rules.)*

## Follow-up after review (2026-10-27)
Decisions 72, 73, 74 and the smaller choices (validity cap, WITHDRAWN, gross limit,
inactive customers, holidays of the pickup state) were confirmed. Three changes followed.

**1. Rejected requests are stored (decision 82, migration V020).** Before, a request with
input errors was only answered, never saved. Now every request that arrives is kept:
the raw body in `bronze.raw_rfq_request` and a `quote.rfq` row with status
`REJECTED_INPUT` and the error codes in the new column `input_errors`, without lines and
quotes. *Why:* frequent errors show where the form or the API is unclear. *The tricky
part:* a rejected request may contain values the table refuses (a 4-digit postcode, no
pickup date, no contact). So only header values that pass the checks are copied, three
columns may be empty for this status only, and the full body stays in bronze. A body
without a usable request id gets `NO-ID-` plus the start of its SHA-256 fingerprint.
*Verify:* `test_rejected_request_is_stored_without_quotes` (Saturday pickup, saved twice,
written once), `test_unreadable_request_keeps_raw_body_and_error_codes` (height 0 and a
4-digit postcode; the raw body is in bronze), `test_body_without_request_id_is_stored`.

**2. Cross-check as a regression test.** A regression test protects what already works:
if a later change moves a price of the history, the test fails. The file
`tests/integration/crosscheck_allowlist.csv` lists the 177 shipments that may differ from
the reference pricer, with the line types, the reason and the decision (1 x 72, 80 x 73,
96 x 74). The test fails on any other difference **and** on a listed difference that
disappeared, so the list always describes reality exactly. After a deliberate rule
change: read the report, then renew the list with
`python scripts\crosscheck_pricing.py --write-allowlist` and commit both.

**3. Yearly price update (runbook).** Quotes use the prices of the pickup date. All 2026
files end on 2027-01-01, so the 2027 files must be loaded before 1 December. Until then a
quote for a January pickup uses the price history (review) or cannot be priced, and
missing surcharges, costs or toll send it to review. One case gives no warning: a
contract that was not renewed (the customer simply gets list prices), so the runbook
checks the number of contracts. The coverage query shows 0 rows for 2027 today: this is
the first open item for pricing, sales and operations.
