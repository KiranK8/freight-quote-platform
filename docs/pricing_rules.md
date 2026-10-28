# Pricing rules (phase 7)

The rules the pricing engine (`pricing_engine/`) follows, step by step. This document was
written before the code; the code cites the step numbers in its docstrings. Business
values are never written here as fixed numbers the engine uses: they come from the rule
tables (`ref.conversion_rule`, `ref.margin_policy`, ...) and the price tables loaded in
phase 6. The numbers below are the values valid today and the worked example.

Related: [business_rules.md](business_rules.md) (rule values), [geography.md](geography.md)
(postcodes, distance, zones), [pipeline.md](pipeline.md) (where the price tables come from),
[pricing_engine.md](pricing_engine.md) (code structure, CLI, trace).

## General rules

| Rule | Meaning |
|---|---|
| Price date | The **pickup date**. Every lookup uses the row valid on it: `valid_from <= price date < valid_to` (empty `valid_to` = open). |
| One version | A lookup that needs one version and finds none is "missing" (see error codes); two price lists on the same level is `MULTIPLE_TARIFFS`. |
| Money | `Decimal`, rounded **half-up to cents on every line** (`ROUND_HALF_UP`). Totals are sums of rounded lines. |
| Percent lines | Calculated on the **rounded** amount they refer to (diesel 11.5 % of the rounded net base 348.86). |
| Comparisons | Margin and the per-100-kg value are compared **unrounded**; shown with 1 decimal (margin) and 2 decimals (per 100 kg). |
| Quantities | Volume rounded half-up to 0.001 m³, loading metres to 0.01 ldm, chargeable weight up to whole kg. |
| Snapshot | All reference rows valid on the price date are read once into an immutable snapshot; the steps are pure functions of request + snapshot (no database, no clock). |
| Trace | Every step writes its inputs, the ids of the rows it used and its result into the calculation trace (`quote.quote.calc_trace`). |

## The 16 steps

| # | Step | Module | Inputs | Output | Reference tables / rules |
|---|---|---|---|---|---|
| 1 | Validate the request | `validation` | request | errors or clean request | `MAX_LENGTH_CM`, `MAX_WIDTH_CM`, `MAX_HEIGHT_CM`, `MAX_UNIT_WEIGHT_KG`, German public holidays |
| 2 | Price date and snapshot | `reference` | pickup date | `ReferenceSnapshot` | every `ref` table below |
| 3 | Measures | `measure` | goods lines | volume, ldm, actual and chargeable kg | `CBM_TO_KG`, `LDM_DIVISOR`, `LDM_TO_KG`, `STACKABLE_LDM_FACTOR`, `GROUPAGE_ROUND_KG` |
| 4 | Service type and vehicle | `service_type` | measures, dedicated truck | GROUPAGE / PART_LOAD / FTL, vehicle | `ref.service_type_rule`, `TRUCK_LDM`, `TRUCK_MAX_KG`, `VEHICLE_*` |
| 5 | Distance, zone, location checks | `location` | postcodes | road km, zone, island ends, review reasons | `ref.postal_code`, `ref.zone_band`, `ref.tariff_zone_map`, `REVIEW_ZONE_EDGE_KM` |
| 6 | Customer, contract, price list | `tariff` | customer, date | contract, price list | `ref.customer`, `ref.customer_contract`, `ref.tariff` |
| 7 | Base freight | `base` | measures, zone, km, price list | base freight line | `ref.tariff_line`, `ref.part_load_rate`, `ref.ftl_rate`, `BREAK_WEIGHT_ENABLED`, `ref.lane_price_history` (fallback) |
| 8 | Discount and minimum charge | `discount` | base, contract | discount line, minimum top-up, net base | contract `discount_pct`, `ref.tariff.minimum_charge` |
| 9 | Surcharges | `surcharges` | options, measures, net base | surcharge lines | `ref.surcharge_rule`, `ref.service_level`, `ref.packaging_type` |
| 10 | Diesel | `diesel` | net base, contract | diesel line | `ref.diesel_index`, `ref.diesel_floater_band`, contract `diesel_mode` |
| 11 | Toll | `toll` | net base, km, vehicle, contract | toll line | contract `toll_mode`, `ref.surcharge_rule` TOLL, `ref.toll_rate`, `ref.vehicle_toll_class`, `TOLL_KM_SHARE`, `TOLL_CO2_CLASS` |
| 12 | Totals and VAT | `totals` | lines | net, VAT, gross | `ref.charge_type.vat_applicable`, `ref.vat_rate` |
| 13 | Cost | `cost` | measures, zone, km, options | cost lines and total | `ref.subcontractor`, `ref.cost_rate`, `ref.cost_extra`, `PART_LOAD_COST_FACTOR` |
| 14 | Margin | `totals` | net, cost | margin % | - |
| 15 | History check | `history` | lane, band, net base | BELOW / WITHIN / ABOVE / NO_HISTORY | `ref.lane_price_history`, `ref.history_weight_band` |
| 16 | Decision | `decision` | everything above | SHOWN or PENDING_APPROVAL and reasons | `ref.margin_policy`, `ref.quote_settings` |

### Step 1 - Validate the request
- Every goods line: quantity >= 1, length, width, height > 0, weight > 0; length <=
  `MAX_LENGTH_CM` (1360), width <= `MAX_WIDTH_CM` (245), height <= `MAX_HEIGHT_CM` (270),
  weight per unit <= `MAX_UNIT_WEIGHT_KG` (10,000). Packaging code must exist in
  `ref.packaging_type`.
- Pickup date not before today and a working day: not Saturday, Sunday or a public holiday
  of the pickup postcode's federal state (package `holidays`; nationwide holidays when
  the state is unknown).
- ADR goods need at least one UN number (4 digits); insurance needs a goods value > 0.
- Customer requests: the customer number must exist. Guests need an e-mail address.
- Postcodes: 5 digits (country DE). Another country -> `OUT_OF_SCOPE` (step 5).
- Requested service levels must exist in `ref.service_level`; STANDARD is always priced.
- Any error stops pricing; the request is answered with all errors at once (`REJECTED_INPUT`).

### Step 2 - Price date and snapshot
Price date = pickup date. `load_snapshot(conn, price_date)` reads every row valid on that
date (as `api_user`) into an immutable `ReferenceSnapshot`; postcodes, distance and zone of
the request are added with `with_geography(...)`. Rows keep their ids (tariff line id,
surcharge id, contract id, cell reference) for the trace.

### Step 3 - Measures
Per goods line: volume = L × W × H / 1,000,000 × quantity (m³); loading metres =
L × W / 10,000 / `LDM_DIVISOR` × quantity, × `STACKABLE_LDM_FACTOR` if the line is stackable;
actual weight = weight per unit × quantity. Shipment totals are the sums (volume rounded to
0.001, ldm to 0.01).

Chargeable weight = highest of actual kg, `CBM_TO_KG` × m³ and `LDM_TO_KG` × ldm, rounded up
to whole kg. **Groupage only:** above 100 kg it is rounded up to a multiple of
`GROUPAGE_ROUND_KG` (100); up to 100 kg it stays in whole kg and is priced per shipment
(decision 47).

### Step 4 - Service type and vehicle
- Temperature-controlled goods -> `OUT_OF_SCOPE` (not offered).
- More than `TRUCK_MAX_KG` (24,000 kg chargeable) or `TRUCK_LDM` (13.6 ldm) ->
  `OVER_TRUCK_CAPACITY`: not priced, review.
- "Dedicated truck" requested -> FTL.
- Otherwise the first type of `ref.service_type_rule` (by priority) whose limits the
  shipment fits: chargeable kg (before the 100 kg rounding) <= `max_chargeable_kg` and
  ldm <= `max_ldm`. GROUPAGE 3,000 kg / 6 ldm, PART_LOAD 15,000 kg / 11 ldm, FTL 24,000 kg / 13.6 ldm.
- FTL vehicle (new rules, ASSUMPTION): the smallest that carries the actual weight and the
  ldm: 7.5t (`VEHICLE_7_5T_MAX_KG` 2,500 kg, `VEHICLE_7_5T_MAX_LDM` 6), 12t
  (`VEHICLE_12T_MAX_KG` 5,000 kg, `VEHICLE_12T_MAX_LDM` 7.2), else 40t (`TRUCK_MAX_KG`,
  `TRUCK_LDM`). Part loads are costed on the 40t rate.

### Step 5 - Distance, zone and location checks
Distance and zone come from `pricing_engine/geo.py` (phase 4, decisions 31-40): road km =
straight km × `DETOUR_FACTOR`, at least `MIN_DISTANCE_KM`; zone by the relation rule
(depot catchment -> zone map, both in catchment -> zone 1, else the band of the road km).
Island ends: each end whose postcode has `island_surcharge`.

Location review (decided in phase 7, proposal of phase 4):

| Condition | Reason code |
|---|---|
| A postcode with `review_required` (seed `postcode_exception`, e.g. 87491 Jungholz) | `POSTCODE_REVIEW_REQUIRED` |
| A postcode located only by its PLZ2 area centre | `POSTCODE_PLZ2_CENTROID` |
| A postcode located by its PLZ3 area centre **and** the road km is within `REVIEW_ZONE_EDGE_KM` (15 km) of a zone band edge (`km_from`/`km_to` of `ref.zone_band`) | `POSTCODE_PLZ3_NEAR_ZONE_EDGE` |

These reasons do not stop pricing; they force `PENDING_APPROVAL` (step 16).

### Step 6 - Customer, contract and price list
- **Customer**: `ref.customer` (current row). Status `BLOCKED` -> `OUT_OF_SCOPE`; status
  `INACTIVE` -> warning `CUSTOMER_INACTIVE` (priced normally).
- **Contract**: the customer's contract valid on the price date (`ref.customer_contract`);
  gives discount, diesel mode, toll mode. None -> no discount, floater, catalogue toll.
- **Price list (groupage)**, first level that has one valid on the price date:
  1. the customer's own list (`owner = CUSTOMER`, `owner_ref` = customer number),
  2. the list of the customer's group (`owner = GROUP`, `owner_ref` = customer group),
  3. the standard list (`owner = STANDARD`).
  Two lists on the same level -> `MULTIPLE_TARIFFS` (not priced, review).
- **Guests** (`guest_price_mode` = STANDARD_TARIFF_ONLY): standard list only, no contract,
  no discount.
- Part load and FTL use `ref.part_load_rate` / `ref.ftl_rate` valid on the price date.

### Step 7 - Base freight
| Service type | Formula | Line basis |
|---|---|---|
| GROUPAGE, unit PER_100KG | chargeable kg / 100 × price of the line `kg_from < kg <= kg_to` of the zone | PER_100KG |
| GROUPAGE, unit PER_SHIPMENT (<= 100 kg) | price of the bracket | FLAT |
| PART_LOAD | ldm × price per ldm of the km band `km_from < km <= km_to` (0 km in the first band) | PER_LDM |
| FTL | max(road km × price per km of the vehicle and km band, minimum price of the band) | PER_KM (or FLAT at the minimum) |

- **Break weight** (`BREAK_WEIGHT_ENABLED`, new rule, ASSUMPTION, **0 = off**): when on, a
  PER_100KG shipment is also priced at the first chargeable weight of the next bracket
  (`kg_to` + `GROUPAGE_ROUND_KG`) with that bracket's price; the lower amount is charged and
  the trace says which. Off by default; the example is unchanged either way (open question).
- **On request**: a cell marked "auf Anfrage" (`on_request`) gives no price ->
  `ON_REQUEST_PRICE` (review) and the history fallback below is tried.
- **History fallback** (no price list valid on the date, or on request): base = list
  median of the lane band (`list_median` of the customer's row, else of the ALL row, see
  step 15) × chargeable kg / 100 (GROUPAGE, PART_LOAD) or × road km (FTL);
  `price_source = HISTORY_FALLBACK`, always review. Groupage up to 100 kg has no history.
- **No price list and no history**: no price; request status `NEEDS_APPROVAL`, review item
  `NO_TARIFF_NO_HISTORY`.

### Step 8 - Discount and minimum charge
- Discount = base × contract `discount_pct` / 100, rounded; its own **negative line**
  (`DISCOUNT`). 0 % -> no line.
- Net base = base - discount. If the price list has a minimum charge (groupage lists) and
  the net base is below it, a `MIN_CHARGE` line tops it up: **net base = max(base - discount,
  minimum charge)**. (Changed in phase 7: the reference pricer of phase 5 applied the
  minimum before the discount, decision 47; see decision 72.)

### Step 9 - Surcharges
Each requested option or condition triggers a charge code; the amount comes from the rule
of `ref.surcharge_rule` valid on the price date, by its `calc_method`, then clipped to
`min_amount` / `max_amount`:

| calc_method | Amount | Basis |
|---|---|---|
| PER_SHIPMENT | value × count (count = 1, or the number of island ends) | FLAT |
| PER_UNIT | value × units (pallets: lines whose packaging `counts_as_pallet`) | PER_PALLET |
| PER_100KG | value × chargeable kg / 100 | PER_100KG |
| PER_KM | value × road km | PER_KM |
| PERCENT_OF_BASE | value % of the net base (after discount and minimum) | PERCENT |
| PERCENT_OF_GOODS_VALUE | value % of the goods value, at least `min_amount` | PERCENT |
| PER_HOUR | never quoted (waiting time is invoiced afterwards; quote terms say so) | - |

| Trigger | Charge code |
|---|---|
| service level EXPRESS / FIXED_DAY / FIXED_TIME | `ref.service_level.charge_code` (EXPRESS 35 % of net base; FIXED_DAY 20.00; FIXED_TIME 45.00) |
| Avis | AVIS 15.00 |
| tail lift at pickup / at delivery | TAIL_LIFT_PICKUP / TAIL_LIFT_DELIVERY 25.00 each |
| pallet exchange | PALLET_EXCHANGE 4.50 per pallet |
| ADR | ADR 3.00 per 100 kg chargeable (needs UN numbers, step 1) |
| island end (pickup and/or delivery) | ISLAND 45.00 per island end |
| insurance requested | INSURANCE 0.10 % of goods value, at least 10.00 (only on request; needs goods value) |

A triggered charge without a valid rule -> `REFERENCE_DATA_MISSING` (review), line left out.

### Step 10 - Diesel
- Contract `diesel_mode = FIXED`: the contract's percentage.
- Otherwise floater: the diesel index of the **month before the price date**, band of
  `ref.diesel_floater_band` with `price_from <= index < price_to`. If that month is not
  published yet, the latest published month is used and the warning `DIESEL_PROVISIONAL`
  is added (no review).
- Diesel = net base × % / 100, rounded.

### Step 11 - Toll
| Case | Toll |
|---|---|
| Contract `toll_mode = PERCENT` | net base × contract % / 100 |
| Contract `toll_mode = INCLUDED` | no toll line (trace notes "included") |
| Contract `toll_mode = PER_KM` | contract EUR per km × road km |
| No contract (or guest), GROUPAGE / PART_LOAD | net base × catalogue TOLL % (`ref.surcharge_rule` TOLL, 9.5 %) |
| No contract (or guest), FTL | road km × `TOLL_KM_SHARE` (0.9) × ct/km of the vehicle's toll class (`ref.vehicle_toll_class` -> `ref.toll_rate`, CO2 class `TOLL_CO2_CLASS` 1) / 100 (new in phase 7, decision 73) |

No toll table valid on the date for an FTL toll -> `REFERENCE_DATA_MISSING` (review).

### Step 12 - Totals and VAT
Net total = sum of all lines (discount negative). Each line gets the VAT rate valid on the
price date if its charge type is `vat_applicable`, else 0. VAT = the sum of the
VAT-applicable lines × rate, **rounded once per rate** (rounding each line would give
94.65 instead of 94.64 in the example). Gross = net + VAT.

### Step 13 - Cost
- Subcontractor: the one whose areas contain the **first digit of the delivery postcode**
  (`ref.subcontractor`, decision 49).
- GROUPAGE: `ref.cost_rate` of that subcontractor, zone and weight bracket (PER_100KG ×
  chargeable kg / 100, or PER_SHIPMENT).
- FTL: `ref.cost_rate` FTL of the vehicle and km band × road km.
- PART_LOAD: 40t FTL cost per km × road km × ldm / `TRUCK_LDM` × `PART_LOAD_COST_FACTOR` (1.15).
- Diesel on cost = cost freight × the **floater %** of step 10; toll on cost = cost freight ×
  the **catalogue TOLL %** (decision 49).
- Cost extras (`ref.cost_extra`) for the same triggers: AVIS, TAIL_LIFT_PICKUP /
  TAIL_LIFT_DELIVERY per stop, PALLET_EXCHANGE per pallet, ADR per 100 kg, ISLAND per island
  end, INSURANCE premium % of goods value. Express and fixed dates have no cost extra.
- A missing cost row -> `REFERENCE_DATA_MISSING` (review); margin unknown.

### Step 14 - Margin
Margin % = (net total - cost total) / net total × 100, compared unrounded, shown with one
decimal.

### Step 15 - History check
- Band: `ref.history_weight_band` of the service type (GROUPAGE by chargeable kg, PART_LOAD
  and FTL by ldm), `(from, to]`.
- Lane: PLZ2 of pickup and delivery, service type, band.
- Scope: the customer's own row (`scope = CUSTOMER`, published only with at least
  `min_shipments` = 5); otherwise the ALL row; guests always ALL.
- Measure: per 100 kg chargeable (GROUPAGE, PART_LOAD), per road km (FTL).
  - CUSTOMER scope: the quote's **net base** (after discount) vs `p10` / `p90`.
  - ALL scope (decision 90): the quote's **standard-list equivalent** vs `list_p10` /
    `list_p90`. Standard-list equivalent = base before discount x standard list price /
    price of the list actually used, for the same zone and weight bracket on the date
    (factor 1 on the standard list, for part loads and full trucks). Each past shipment is
    converted the same way (net base / (1 - its discount share) x the same factor on its
    ship date), so customers with different discounts **and own price lists** are
    compared fairly. Example: KT-2250 charges 13.59 per 100 kg where the standard list
    has 15.80; its standard equivalent is 15.80.
- Result: value < p10 `BELOW`, value > p90 `ABOVE`, else `WITHIN`; no row, groupage up to
  100 kg (per-shipment price), or no price on both lists `NO_HISTORY`.

### Step 16 - Decision
`SHOWN` only if **all** hold, otherwise `PENDING_APPROVAL` with **every** reason that applies:

| Condition | Reason code if not met |
|---|---|
| margin >= `min_margin_pct` of the service type (`ref.margin_policy`) | `MARGIN_BELOW_FLOOR` |
| gross <= `max_auto_quote_eur` (5,000) | `GROSS_ABOVE_AUTO_LIMIT` |
| history `WITHIN` or `NO_HISTORY` | `HISTORY_BELOW` / `HISTORY_ABOVE` |
| `price_source = TARIFF` | `HISTORY_FALLBACK` |
| `auto_quote_enabled` = true | `AUTO_QUOTE_DISABLED` |
| no review reason from steps 5-13 | the reason itself (`POSTCODE_*`, `ON_REQUEST_PRICE`, `REFERENCE_DATA_MISSING`) |

Requests that cannot be priced at all get no quote; the request status is `NEEDS_APPROVAL`
and a review item is written (`OUT_OF_SCOPE`, `OVER_TRUCK_CAPACITY`, `MULTIPLE_TARIFFS`,
`NO_TARIFF_NO_HISTORY`).

## Options
`price_options(request)` prices **STANDARD** plus every other service level the request
asks for (EXPRESS, FIXED_DAY, FIXED_TIME), sharing steps 1-8 (measures, geography,
contract, base freight). Each option is its own quote with its own decision.

## Saving (store)
One transaction as `api_user`: the raw request (`bronze.raw_rfq_request`), `quote.rfq` +
`rfq_line`, one `quote.quote` + `quote_line` rows per option (id from
`quote.next_quote_id()`, version 1, issue date, valid until = issue date +
`validity_days`, but not after the pickup date, guests get a `public_token`), a
`quote_event` SHOWN for shown quotes, review items for `PENDING_APPROVAL` quotes
(entity QUOTE) and unpriced requests (entity RFQ). The same `request_id` again returns the
saved quotes and writes nothing. A changed request (`previous_request_id`) prices again and
saves **version 2** of the same quote ids; version 1 is kept (status `WITHDRAWN`).
Requests with input errors are stored too (decision 82): the raw body in bronze and a
`quote.rfq` row with status `REJECTED_INPUT` and the error codes, no quotes.

## Reason, warning and error codes

**Decision and review reasons**

| Code | Step | Meaning |
|---|---|---|
| `MARGIN_BELOW_FLOOR` | 16 | Margin under the minimum of the service type |
| `GROSS_ABOVE_AUTO_LIMIT` | 16 | Gross amount above the auto-quote limit |
| `HISTORY_BELOW` / `HISTORY_ABOVE` | 15 | Price outside p10-p90 of the lane |
| `HISTORY_FALLBACK` | 7 | Base freight from the history median, not from a price list |
| `AUTO_QUOTE_DISABLED` | 16 | Automatic quotes switched off |
| `POSTCODE_REVIEW_REQUIRED` | 5 | Postcode on the exception list |
| `POSTCODE_PLZ2_CENTROID` | 5 | Postcode located only by its PLZ2 area |
| `POSTCODE_PLZ3_NEAR_ZONE_EDGE` | 5 | PLZ3 area location and road km close to a zone edge |
| `ON_REQUEST_PRICE` | 7 | Price list cell "on request" |
| `REFERENCE_DATA_MISSING` | 9-13 | A needed rule or rate is not valid on the price date |

**Not priced (request `NEEDS_APPROVAL`)**

| Code | Step | Meaning |
|---|---|---|
| `OUT_OF_SCOPE` | 4-6 | Temperature control, postcode outside Germany or customer blocked |
| `OVER_TRUCK_CAPACITY` | 4 | More than one full truck |
| `MULTIPLE_TARIFFS` | 6 | Two price lists on the same level |
| `NO_TARIFF_NO_HISTORY` | 7 | No price list and no history |

**Warnings (no review)**: `DIESEL_PROVISIONAL` (step 10), `CUSTOMER_INACTIVE` (step 6),
`BREAK_WEIGHT_APPLIED` (step 7), `WAITING_TIME_NOT_QUOTED` (step 9, always, as a note).

**Input errors (request `REJECTED_INPUT`, step 1)**: `DIMENSION_INVALID`,
`DIMENSION_TOO_LARGE`, `WEIGHT_INVALID`, `WEIGHT_TOO_HIGH`, `PACKAGING_UNKNOWN`,
`PICKUP_IN_PAST`, `PICKUP_NOT_WORKING_DAY`, `ADR_NEEDS_UN_NUMBERS`,
`INSURANCE_NEEDS_GOODS_VALUE`, `POSTCODE_INVALID`, `POSTCODE_UNKNOWN`, `CUSTOMER_UNKNOWN`,
`CONTACT_MISSING`, `SERVICE_LEVEL_UNKNOWN`, `REQUEST_INVALID` (body unreadable),
`REQUEST_ID_REUSED` (store: same id, other content). Rejected requests are stored with
these codes in `quote.rfq.input_errors`.

## Worked example (by hand)

Customer 4711, 4 Euro pallets 120 × 80 × 150 cm, 1,450 kg in total, not stackable,
20457 Hamburg -> 80331 München, pickup Tuesday 2026-11-10, Avis, tail lift at delivery,
pallet exchange, insurance on 18,000 EUR goods value.

| Step | Calculation | Result |
|---|---|---|
| 1 | dimensions within limits, 2026-11-10 is a working day in Hamburg, insurance has a goods value | valid |
| 2 | price date = 2026-11-10 | snapshot of 2026-11-10 |
| 3 | volume 1.2 × 0.8 × 1.5 × 4 = 5.760 m³ -> 1,440 kg; ldm 1.2 × 0.8 / 2.4 × 4 = 1.60 -> 2,400 kg; actual 1,450 kg | chargeable **2,400 kg** |
| 4 | 2,400 kg <= 3,000 and 1.60 <= 6 | **GROUPAGE** |
| 5 | 611.250 km straight × 1.25 = 764 km; 20457 in the catchment, area 80 in the zone map | **764 km, zone 7** (MAP_FROM_DEPOT), both postcodes EXACT, no island |
| 6 | contract RV-2026-4711 (8 %, floater, toll 9.5 %); no own or group list for 4711 | price list **STD-20260101** |
| 7 | line STD-20260101/7/2000 (2,000-2,500 kg, cell I19) 15.80 per 100 kg × 24 | base **379.20** |
| 8 | 379.20 × 8 % = 30.336 -> 30.34; 348.86 >= minimum 45.00 | discount **-30.34**, net base **348.86** |
| 9 | Avis 15.00; tail lift delivery 25.00; pallet exchange 4 × 4.50 = 18.00; insurance 18,000 × 0.10 % = 18.00 (>= 10.00) | **76.00** |
| 10 | index October 2026 = 1.620 -> band 1.600-1.650 = 11.5 %; 348.86 × 11.5 % = 40.1189 | diesel **40.12** |
| 11 | contract toll 9.5 % × 348.86 = 33.1417 | toll **33.14** |
| 12 | 379.20 - 30.34 + 40.12 + 33.14 + 15.00 + 25.00 + 18.00 + 18.00; VAT 498.12 × 19 % = 94.6428 | net **498.12**, VAT **94.64**, gross **592.76** |
| 13 | SUB1 (delivery area 8): 11.90 × 24 = 285.60; diesel 11.5 % = 32.84; toll 9.5 % = 27.13; Avis 5.00; tail lift 18.00; pallets 4 × 3.50 = 14.00; insurance 18,000 × 0.06 % = 10.80 | cost **393.37** |
| 14 | (498.12 - 393.37) / 498.12 = 21.03 % | margin **21.0 %** |
| 15 | band KG_2500, lane 20 -> 80, customer row n = 14; 348.86 / 24 = 14.536 between 13.90 and 15.40 | **WITHIN** (shown 14.54) |
| 16 | 21.03 >= 12; 592.76 <= 5,000; WITHIN; TARIFF; auto quote on; no review reason | **SHOWN** |

Quote lines: BASE_FREIGHT 379.20, DISCOUNT -30.34, DIESEL 40.12, TOLL 33.14, AVIS 15.00,
TAIL_LIFT_DELIVERY 25.00, PALLET_EXCHANGE 18.00, INSURANCE 18.00. Valid until
2026-11-10 (issued 2026-10-27 + 14 days).
