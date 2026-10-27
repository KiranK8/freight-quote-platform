# Pricing engine

The package `pricing_engine/` turns a freight request into priced quote options, decides
whether each option may be shown to the customer, and saves request and quotes. The
rules it follows are in [pricing_rules.md](pricing_rules.md); this page describes the code.

## Architecture

```
request JSON ──► models.parse_request ──► QuoteRequest
                                              │
  database (api_user) ──► reference.load_snapshot(price date) ──► ReferenceSnapshot
                          reference.load_geography(pickup, delivery)  (phase 4 geo module)
                                              │
                         engine.price(request, snapshot)   ← pure: no database, no clock
                                              │
                                         QuoteResult (options, decisions, trace)
                                              │
                         store.save(conn, request, result) ──► bronze, quote.*, ops.review_queue
```

| Module | Step(s) | What it does |
|---|---|---|
| `models.py` | 1 | Request and result models (Pydantic); first input checks with error codes |
| `validation.py` | 1 | Checks that need rules or dates: size limits, packaging, customer, postcodes, working day |
| `reference.py` | 2 | `ReferenceSnapshot` (immutable rows valid on one date), loader, JSON form, fake builder for tests |
| `measure.py` | 3 | Volume, loading metres, actual and chargeable weight |
| `service_type.py` | 4 | Service type, groupage rounding, FTL vehicle, over-capacity |
| `location.py` | 5 | Island ends, postcode review rule (zone edges) |
| `tariff.py` | 6 | Contract and price list (customer -> group -> standard) |
| `base.py` | 7 | Base freight (groupage, part load, FTL), break weight, history fallback |
| `discount.py` | 8 | Discount line, minimum charge top-up, net base |
| `surcharges.py` | 9 | Triggers and amounts of the surcharges |
| `diesel.py` | 10 | Floater or fixed diesel % |
| `toll.py` | 11 | Toll by contract, catalogue % or toll table |
| `totals.py` | 12, 14 | Line order, VAT, totals, margin |
| `cost.py` | 13 | Subcontractor cost, diesel and toll on cost, cost extras |
| `history.py` | 15 | Lane band and verdict |
| `decision.py` | 16 | SHOWN or PENDING_APPROVAL with reasons |
| `trace.py` | all | Trace entries and the plain-language explanation |
| `engine.py` | all | `price`, `price_options`, `recompute`, snapshot cache, `ENGINE_VERSION` |
| `store.py` | - | Saving in one transaction (idempotent, versions, rejected requests) |
| `cli.py` | - | `price` and `explain` commands |

### The 16 steps

```mermaid
flowchart TD
    A[1 Validate request] --> B[2 Price date = pickup date<br/>reference snapshot]
    B --> C[3 Measures<br/>volume, ldm, chargeable kg]
    C --> D{4 Service type<br/>and vehicle}
    D -- over one truck / out of scope --> X[Not priced:<br/>NEEDS_APPROVAL + review item]
    D --> E[5 Distance, zone,<br/>location review]
    E --> F{6 Contract and<br/>price list}
    F -- two lists on one level --> X
    F --> G{7 Base freight}
    G -- no list price --> H[History fallback]
    H -- no history --> X
    H --> I
    G --> I[8 Discount and<br/>minimum charge]
    I --> J[9 Surcharges<br/>per service level]
    J --> K[10 Diesel]
    K --> L[11 Toll]
    L --> M[12 Totals and VAT]
    M --> N[13 Cost]
    N --> O[14 Margin]
    O --> P[15 History check]
    P --> Q{16 Decision}
    Q --> R[SHOWN]
    Q --> S[PENDING_APPROVAL<br/>with all reasons]
```

Steps 1-8, 10, 11 and 15 run once per request; 9 and 12-16 once per service level
(STANDARD plus the requested EXPRESS / FIXED_DAY / FIXED_TIME). Steps 10 and 11 do not
depend on the service level (they are percentages of the net base or depend on km).

### Why pure functions on a snapshot
- The same request with the same snapshot always gives the same result (tested twice per
  property test case and by `recompute`).
- Unit tests build a small snapshot in memory (`reference.snapshot_builder()`), so every
  rule is tested without a database.
- A quote can be explained and recalculated later from the rows stored in its trace,
  even after the rule tables or price lists changed.
- A warm snapshot prices a request in about 25 ms (target: under 200 ms).

## Command line

```powershell
python -m pricing_engine.cli price pricing_engine\examples\request_4711.json
python -m pricing_engine.cli price pricing_engine\examples\request_guest.json --save
python -m pricing_engine.cli explain Q-2026-000088
python scripts\crosscheck_pricing.py
```

`price` prints measures, notes and one table per option (lines, net, VAT, gross, cost,
margin, history, decision with reasons). `--save` stores everything; the same request id
again prints "Already saved". `explain` reads a saved quote, prints the trace in sentences
and recalculates the quote from the trace ("identical").

## Reading a trace

`quote.quote.calc_trace` (JSON) has:

| Key | Content |
|---|---|
| `engine_version` | Version of the engine (`ENGINE_VERSION`) |
| `price_date`, `today` | Pickup date (all lookups) and issue date |
| `request` | The request exactly as priced |
| `snapshot` | The reference rows the request can use (customer, contract, price lists of its zone, rules, surcharges, diesel, toll, cost, lane history, geography) |
| `steps` | One entry per step (and option): `step`, `name`, `option`, inputs, ids of the rows used, result |

Example entries of the worked example:

```json
{"step": 7, "name": "base_freight", "price_source": "TARIFF",
 "line": {"charge_code": "BASE_FREIGHT", "rate": "15.8000", "quantity": "24",
          "amount": "379.20", "source_tariff_line_id": "STD-20260101/7/2000"}}
{"step": 10, "name": "diesel", "pct": "11.50", "source": "FLOATER 2026-10 1.620 -> 1.600-1.650"}
{"step": 16, "name": "decision", "option": "STANDARD", "status": "SHOWN", "reasons": []}
```

To check a number: find the step, look at the source id (price list line, surcharge id,
contract id, floater band) and compare with the row in `ref`. `engine.recompute(trace)`
prices the stored request with the stored rows again; the result must be identical.

## Adding a surcharge type

Example: a new "Messezuschlag" (trade fair surcharge) of 30.00 per shipment.

1. Add the charge code (e.g. `TRADE_FAIR`) to `dbt_project/seeds/charge_type.csv` (names,
   category, VAT, sort order) and its spellings to `charge_alias.csv`.
2. Add the row to the surcharge price file; the pipeline publishes it in
   `ref.surcharge_rule` with `calc_method` `PER_SHIPMENT` and its validity.
3. Add the request option (e.g. `accessorials.trade_fair`) to `models.Accessorials` and its
   trigger to `surcharges.triggers()`; if it has a purchase cost, add the cost extra row
   (`ref.cost_extra`).
4. Add a unit test (amount, missing rule -> `REFERENCE_DATA_MISSING`) and a scenario test.
5. Run `pytest`, `ruff check .` and the cross-check; describe the rule in
   [pricing_rules.md](pricing_rules.md), step 9.

The amount itself never goes into the code: `surcharge_line()` calculates any
`calc_method` (PER_SHIPMENT, PER_UNIT, PER_100KG, PER_KM, PERCENT_OF_BASE,
PERCENT_OF_GOODS_VALUE) from the rule row, including `min_amount` / `max_amount`.

## Tests

| File | Marker | What |
|---|---|---|
| `tests/unit/test_pricing_steps.py` | - | every step on the fake snapshot, edge cases (bracket 2000/2001, km bands, minimum, per-shipment bracket, stackable, zero discount, insurance minimum, two island ends, toll modes, holidays) |
| `tests/unit/test_pricing_properties.py` | - | Hypothesis: chargeable >= actual and monotonic; net = sum of lines; gross = net + VAT; 2 decimals; repeatable |
| `tests/integration/test_pricing_scenarios.py` | db | golden example vs `example_expected.csv`, 30 scenarios on the real data, store (idempotent, version 2, guest token, review items), recompute, < 200 ms |
| `tests/integration/test_pricing_crosscheck.py` | db | regression: every clean historical shipment vs the reference pricer (about 40 s); only the 177 shipments of `crosscheck_allowlist.csv` (decisions 72-74) may differ, in exactly the listed line types |

After a deliberate rule change that alters historical prices: check the new
differences in the report, then renew the list with
`python scripts\crosscheck_pricing.py --write-allowlist` and commit it with the change.
