# Phase 8 study notes: 2027 data, the API contract and the acceptance tests

## The big picture
Phase 8 prepares everything the API (phase 9) and the website (phase 10) need, without
building them yet:

```
(A) 2027 reference data      the yearly price update, practised with the generator
(B) the contract             what the browser sends, what it gets back, what errors look like
(C) the acceptance test set  30 requests + invalid requests + flows, with expected answers
                             from independent sources, and a runner that plays them
```

## Concepts in simple words
| Concept | Meaning |
|---|---|
| Acceptance test | Checks the system from the outside, like a customer: a request exactly as the website sends it goes in, the answer exactly as the customer sees it comes out. Unit tests (phase 7) check one step from the inside; scenario tests check engine rules with real data. An acceptance test does not care how the code is built, only what the customer gets. |
| Contract | The written agreement between website and API: field names, types, allowed values, error format. Fixed first, so both sides can be built and tested separately. |
| Fixed "today" (clock) | Whether a pickup date is allowed, how long a quote is valid and which diesel month counts depend on today. Tests use a fixed day (2026-11-02), otherwise they would pass today and fail next week. |
| Independent expected answer | An expected value that does not come from the code under test: the reference pricer, a hand calculation, or engine output that a person reviewed (BASELINE). Copying the engine's output would only test that the engine agrees with itself. |
| Driver | The part of the runner that sends a case to the system. Now: straight into the engine (EngineDriver). Phase 9: over HTTP to the API (HttpDriver) - same cases, same expectations. |
| Coverage matrix | A table: every reason code, warning, surcharge, service type and level, and which case tests it. Empty cells are gaps. |
| Mutation check | Break one rule on purpose (e.g. diesel 12 % instead of 11.5 %) and confirm that some test fails. A test set that never fails proves nothing. |

## How phases 9 and 10 will use this
- **Phase 9 (API):** the API validates the body with `common/contracts`, maps it with the
  mapping functions, calls the engine and the store, and answers with `QuoteResponse` or
  `ErrorResponse`. The acceptance runner switches to the HttpDriver; all cases must pass
  unchanged.
- **Phase 10 (website):** the form is built from the JSON Schemas in `docs/contracts/`;
  error messages come back per field in German and English; the browser never calculates
  a price.

## Step 1: prerequisites
Phase 7 merged (f7e0445), branch `phase-08-acceptance-tests`, freight-db healthy, pipeline
SUCCESS, 319 tests passed, the coverage query of the runbook showed **0 rows for 2027** in
every table: exactly the situation the yearly checklist warns about.

## Step 2: 2027 data in the generator (practising the yearly price update)
**What and why.** In real life, pricing, sales and operations deliver next year's files
before 1 December. Here the generator plays them. Rule of the exercise: 2025/2026 and the
worked example must not change by a single byte.
**How.** `config.yaml` got a third price version "2027" and a block `year_2027` (standard
+3 %, each customer/group list +2 to +4 %, rates +3 %, Avis 16.00, costs +2.5 %, 4 contracts
not renewed). Each 2027 value is derived from the version valid on 31.12.2026. New random
draws use their own streams (`tariffs-2027`, `contracts-2027`), and new contracts are
written after all existing ones, so earlier random numbers - and therefore earlier files -
stay the same.
**Result.**
- 31 new files (30 contracts `contract_<no>_2027.docx`, `toll_rates_2027.pdf`).
- 10 changed workbooks (a new sheet each): new SHA-256, loaded as **version 2** of the same
  logical file. 10 ground truth tables gained 2027 rows.
- Unchanged: shipments, invoices, customers, diesel, every 2025/2026 contract, the 2026 toll
  table, `example_expected.csv`, `lane_history_expected.csv`.
- Pipeline: 41 files loaded; reconciliation 100 % (2,954 reference rows instead of 1,903).
- Coverage query: 2027 rows everywhere, 30 contracts; the contract check names 3935, 4800,
  5136, 5804 (no renewal - on purpose).
- Example with pickup 2027-01-12: 16.27 x 24 = 390.48, discount -31.24, Avis 16.00, net
  511.68, gross 608.90, cost 403.03 (11.90 x 1.025 = 12.20 per 100 kg), margin 21.2 %,
  SHOWN, **DIESEL_PROVISIONAL** (December 2026 index not published; October used).
**What went wrong on the way.** Two phase 7 scenario tests assumed "no price list in 2027";
they now use January 2028. The generator tests count files (91 -> 122) and contracts
(40 -> 70) and were updated; a new test checks the 2027 rules.
**Lesson.** At first a re-delivered workbook replaced its earlier version completely, so
next year had to come as an extra sheet. The review changed this (decision 92, see "Review
fixes" below): a newer version now replaces only the periods it contains.

## Step 3: the contract between website and API (`common/contracts/`)
**What and why.** A written agreement, as Pydantic models with schema version "1.0":
`QuoteRequestBody` (what the browser sends), `AuthContext` (who asks - from the login or
the captcha, never from the body), `QuoteResponse` (customer and guest answer),
`AnalystQuoteView` (the same plus cost, margin, history, reasons, trace summary) and
`ErrorResponse`. `python -m common.contracts.export` writes the JSON Schemas to
`docs/contracts/` - the format any program (also the React website) can check against.
**Two levels of checking.**
1. Structure (`parse_body`): types, required fields, **no unknown fields** - a
   `customer_no` in the body is refused (`FIELD_NOT_ALLOWED`), so nobody can ask for another
   customer's prices by editing the request.
2. Business rules (`validate_body`) with an injectable clock: pickup from the next working
   day (`PICKUP_LEAD_WORKING_DAYS`) to 90 days ahead (`PICKUP_MAX_DAYS_AHEAD`, two new rules),
   no weekend or holiday of the pickup's state, postcodes exist, sizes within the packaging
   and `MAX_*` limits, weight within one truck, ADR needs UN numbers, insurance a goods value,
   guests an e-mail and the captcha, terms accepted.
Every error has a field path (`lines[0].height_cm`), a code and a German and English text,
and all errors come at once.

**The example message (shortened):**
```json
{"schema_version": "1.0", "request_id": "3f8e2c1a-7b4d-4e59-a6f0-2d1c9b8e7a65",
 "pickup": {"plz": "20457", "city": "Hamburg", "date": "2026-11-10", "time_window": "08:00-12:00"},
 "delivery": {"plz": "80331", "city": "München"},
 "service_levels": ["STANDARD", "EXPRESS"],
 "extras": {"avis": true, "tail_lift_delivery": true, "pallet_exchange": true},
 "lines": [{"quantity": 4, "packaging": "EUP", "height_cm": 150, "total_weight_kg": 1450,
            "stackable": false}],
 "goods_value_eur": 18000, "insurance_requested": true, "terms_accepted": true}
```
Length and width are missing: the mapping fills 120 x 80 cm from the Euro pallet and lists
both in `defaults_applied`. The answer has two options (592.76 and 738.06 gross), each its
own quote number - and no cost, margin, history or reason code. Full examples:
`docs/api_contract.md`.

**`service.submit`** is the whole path the API will call: structure -> business rules ->
mapping -> engine -> store -> answer (HTTP 200, 422 for input errors, 409 for a reused id).
**Verify:** `tests/unit/test_contracts.py` (24 tests, no database).

## Step 4: test plan and coverage matrix (`docs/acceptance/test_plan.md`)
**How to read the coverage matrix.** Each row is something the system can do or say (a
reason code, a warning, a charge, a service type ...); the right column names the case that
proves it. "phase 7" means the website cannot reach it within the 90-day window (all price
lists are valid until the end of 2027, so "no price list" cannot happen) - the named engine
test covers it instead. An empty cell would be a gap; there is none.
**Real data, not guesses.** Data-dependent cases were found by database searches: the thin
margin of group customer 8284 (4.7 %), a customer lane priced above p90 (2554, 21029 ->
48079), the PLZ3-centre postcode 02619 one km from the 500 km zone edge, the only "auf
Anfrage" cell (KT-6373, zone 8). Two cases were added (PLZ2 centre, inactive customer) and
two adjusted (18 by customer 2622 for toll per km and fixed diesel, 19 with tail lift at
pickup) because no planned case covered these items.
**Finding.** Case 4 (customer 2250 with its own, cheaper price list and no own history) was
compared with the all-customer band and landed BELOW p10 - every quote of such a customer
went to approval. Fixed in the review (decision 90, see "Review fixes" below).

## Step 5: the test data (`tests/acceptance/`)
32 request bodies exactly in the contract format, 16 invalid bodies (each with the field
and code it must produce), 4 flows as YAML (several calls), `cases.yaml` (id, title,
purpose, login, clock, expected outcome, source). A test checks every body against the
exported JSON Schema (the invalid body with `customer_no` must fail it).

## Step 6: expected answers from independent sources
- **REFERENCE** (28 rows): `build_expected.py` uses the reference pricer of phase 5 with a
  new switch `quote_rules=True` that adds the confirmed quote rules (minimum after discount,
  own/group list before the contract, provisional diesel month) - written from the decision
  texts, not copied from the engine. Measures by the documented formulas, zone and km from
  the phase 4 geo module, history from the generator's `lane_history_expected.csv`. All 28
  rows agreed with the engine at the first run.
- **HAND** (1 row): the workbook `docs/acceptance/hand_checks.xlsx` (sheets REQ-0001, REQ-0003,
  REQ-0013) with every step as an Excel formula and every input with its table and row; a
  test evaluates all formulas (package `pycel`) - 54 check cells, all OK.
- **BASELINE** (6 rows): engine output for the cases the generator cannot compute
  (area-centre postcodes, exception list, no price), checked line by line in
  `docs/acceptance/baseline_review.md` - waiting for your approval.

**How to do a hand check.** Open the workbook, sheet REQ-0001. Column B: white cells are
inputs (column C says where they come from), blue cells are formulas - click one to see it.
Column D is the engine's value, column E says OK or DIFF. With a calculator: follow
`docs/acceptance/hand_checks.md` step by step, rounding money to cents after every step.

## Step 7: the runner
`EngineDriver` plays a case like the API will: `service.submit` inside a transaction that is
always rolled back (no test quote stays; a test compares the row counts before and after).
For each case it compares the analyst view with the expected row (18 columns) and checks
the customer answer for forbidden content. `HttpDriver` is the stub for phase 9.
`python -m tests.acceptance.runner --report` -> `docs/reports/phase-08-acceptance.md`.
**Result: 52 of 52** (32 cases, 16 invalid, 4 flows).
**Error found by the runner:** the analyst view rounded the margin to 2 decimals and the
comparison rounded again to 1 (26.4497 -> 26.45 -> 26.5 instead of 26.4). The view now keeps 4
decimals (decision 89). Lesson: round once, at the end.

## Step 8: mutation check
| Mutation | Cases that notice |
|---|---|
| Diesel 11.5 % -> 12 % | 29 |
| CBM_TO_KG 250 -> 300 | 2 (REQ-0007, REQ-0010: where the volume decides the weight) |
| Margin floor 12 % -> 25 % | 20 |
| Island surcharge removed | 1 (REQ-0015) |
| Guest gets 8 % discount | 2 (REQ-0003, REQ-0013) |

Every mutation is caught. Note how few cases notice the volume factor: most shipments are
decided by loading metres; without REQ-0010 (pallets without sizes, defaults with the
maximum height) a wrong CBM factor could slip through.

## Step 9: baseline review
12 values in 6 cases, each with a sentence why it is right (e.g. "02619: zone 6, 14.57 x 24 =
349.68 ... gross 553.67"). Write your name and date into "approved by". The test only warns.

## Review fixes (2026-10-28)

The owner reviewed phase 8 and asked for three changes before the commit.

### 1. History of all customers in standard-list terms (decision 90)
**What and why.** The all-customer band (scope ALL) compared a quote's price before
discount with past prices before discount. An *own price list* is also a kind of discount,
but it was not removed: customer 2250's list is about 14 % below the standard list, so its
prices always looked BELOW. Now every price is first converted to "what the standard list
would charge" (the **standard-list equivalent**):
standard-list equivalent = base before discount x standard list price / price of the list
actually used, for the same zone and weight bracket on that day.
For a shipment on the standard list the factor is 1; part loads and full trucks have only
one rate list, so their factor is also 1. Example: KT-2250 charges 13.59 per 100 kg where
the standard list has 15.80, so the factor is 15.80 / 13.59 and the standard equivalent is
15.80.
**What changed.** dbt `silver.shipment_priced` has a new column `standard_factor` and
`list_measure_value` uses it; the engine converts the quote's base the same way
(`history.standard_equivalent`, the trace says `compared = STANDARD_EQUIVALENT`); the
generator's ground truth and the acceptance expectations use the same rule, written
separately from the price book. The customer's own band is unchanged (4711: 13.90 / 14.60 /
15.40).
**Effect.** 4 all-customer rows that contain own-list shipments moved up 0.8-4.1 %; all
other rows are unchanged. Case 4 is now WITHIN. It still waits for approval, now for one
reason only: its margin is 10.5 %, below the 12 % floor. That is a real business signal
(own list 14 % below standard and toll included in the contract, with the same cost as
4711's shipment), so the case was not changed; it is an open question for sales.
**How to verify.** `pytest tests/unit/test_pricing_steps.py -k "own_list or standard"`;
the pipeline's reconciliation line "Price history = lane_history_expected: 137 of 137".

### 2. Groupage history bands = price brackets from 500 kg (decision 91)
**What and why.** The band 500-1,000 kg covered two price brackets (501-750 and 751-1,000
kg). The heavier half is cheaper per 100 kg, so it often looked BELOW. The bands from 500
kg are now exactly the brackets. A rule value changed, so the **normal rule process** was
used: the version `HIST_2026` ends on 2026-10-28 and the new version `HIST_2026B` starts
that day (dry run: 1 closed, 1 new rule, 11 new bands; backup; load).
**Effect.** The old band had 110 published rows; now 86 rows for 500-750 kg and 3 for
750-1,000 kg. 24 lanes (14 all-customer, 10 own-customer) have no history in either half,
83 have it in one half only. Only 231 usable shipments in the window weigh 751-1,000 kg
(1,336 weigh 501-750), so such quotes mostly get `NO_HISTORY`, which is not a review
reason.
**What could go wrong.** A new version that starts in the past is refused by the loader;
the history is calculated with the rule valid on `history_as_of` (2026-10-31), so the new
version had to start on or before that day.

### 3. Re-delivery replaces only the periods it contains (decision 92)
**What and why.** Before, silver read only the latest version of a file. A supplier who
sent a workbook with only 2027 prices would have wiped the 2026 prices. Now silver reads
**every** version (new model `silver.extraction_versions`) and keeps, per file and
validity start, the rows of the newest version that contains that period (new macro
`newest_version_per_period`). This applies to price lists, surcharges, rates, cost rates
and extras, and toll. Customer files, shipments and contracts keep "latest version only".
**New term: dbt unit test.** A test that gives a model a few made-up input rows and checks
the output rows, without touching the real tables. Nine such tests cover the three
scenarios: (a) a 2027-only file keeps 2026, (b) a corrected 2026-only file replaces 2026
and keeps 2027, (c) a full file replaces both (`models/silver/_redelivery_tests.yml`).
**Effect on today's data.** None: every re-delivered workbook contains all years. The ref
price tables were compared before and after (fingerprint of all rows): identical.
**What could go wrong.** A period cannot be removed by leaving it out of a file any more;
it needs a shorter validity in a new file or a database correction (open question). Unit
test expectations need decimals in quotes ("44.00"), otherwise YAML reads 44.0 and the
comparison fails.

## Common errors and fixes (phase 8)
| Problem | Cause | Fix |
|---|---|---|
| A 2027 change would have changed 2026 files | new random draws from an existing stream shift every later draw | separate random streams (`tariffs-2027`, `contracts-2027`), new contracts written last |
| Two phase 7 tests failed after the 2027 data | they assumed "no price list in 2027" | moved to January 2028 |
| Generator tests failed | file and contract counts grew (91 -> 122, 40 -> 70) | counts updated, new test for the 2027 rules |
| `submit` crashed on a reused id in the rejected path | StoreError not caught there | 409 answer like the priced path |
| German error said "Sunday" | one detail for both languages | details per language (Sonntag / Sunday) |
| Margin 26.5 instead of 26.4 | double rounding | 4 decimals in the analyst view |
| Hundreds of warnings in the test run | pycel (a beta package, used only in this test) uses an old Python feature | warning filter on that one test |

## 10 questions to answer about phase 8
1. How does an acceptance test differ from a phase 7 scenario test? *(It enters through the
   contract exactly like the website and checks what the customer gets, not engine internals.)*
2. Why is the customer never in the request body? *(The body can be edited by the user; the
   customer must come from the login.)*
3. Why does every test run with the clock 2026-11-02? *(Date rules and diesel months depend
   on "today"; a fixed day keeps the tests repeatable.)*
4. Why are expected values not taken from the engine? *(Then the test could never find an
   engine error.)*
5. What do REFERENCE, HAND and BASELINE mean? *(Reference pricer; Excel formulas; reviewed
   engine output.)*
6. Why are 6 cases BASELINE? *(Their postcodes are not exactly located or they have no
   price - the generator's data cannot compute them.)*
7. What does the mutation check prove? *(That each of 5 broken rules makes at least one case
   fail.)*
8. A supplier sends a workbook with only the 2027 prices. What happens to 2026? *(It stays:
   a newer file version replaces only the validity periods it contains, decision 92.)*
9. What does the customer see while a quote waits for approval? *("Your price is being
   checked" - no amounts.)*
10. What changes in phase 9 for the acceptance set? *(Only the driver: HttpDriver sends the
    same bodies to the API; cases and expected answers stay.)*
