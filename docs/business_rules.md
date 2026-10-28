# Business rules

Every value the pricing engine uses besides tariffs, distances and surcharge prices.
Values live in `config/business_rules.yaml`, `config/company.yaml`,
`config/quote_terms.yaml` (loaded into `ref` by `scripts/load_business_rules.py`) and in
the dbt seeds in `dbt_project/seeds/`. How to change one: [how_to_change_a_rule.md](how_to_change_a_rule.md).
Values still to be confirmed: [open_questions.md](open_questions.md).

**Status:** `ASSUMPTION` = working value, not yet confirmed · `CONFIRMED` = confirmed, source in `source_note`.
**Validity:** versions use `[valid_from, valid_to)`: start day included, end day excluded.
A quote always uses the values valid on its price date.

## Example shipment used below
4 Euro pallets, 120 x 80 x 150 cm each, 1,450 kg in total, not stackable,
Hamburg 20457 -> München 80331.

## Calculation steps (pricing engine, phase 7) and the rules they use

Overview by rule area. The engine's exact 16 steps, formulas, reason codes and the
worked example by hand are in [pricing_rules.md](pricing_rules.md).

| Step | What happens | Rules |
|---|---|---|
| 0 | Check both postcodes, distance and tariff zone (see [geography.md](geography.md)) | `ref.postal_code`, `DETOUR_FACTOR`, `MIN_DISTANCE_KM`, `ref.zone_band`, `ref.tariff_zone_map`, `ref.depot_coverage`, `ref.island_postcode` |
| 1 | Recognise packaging and charges in the request | `ref.packaging_alias`, `ref.packaging_type`, `ref.charge_alias` |
| 2 | Volume weight | `CBM_TO_KG` |
| 3 | Loading metres | `LDM_DIVISOR`, `STACKABLE_LDM_FACTOR` |
| 4 | Loading-metre weight | `LDM_TO_KG` |
| 5 | Chargeable weight (highest of real, volume and ldm weight; groupage rounded up) | `GROUPAGE_ROUND_KG` |
| 6 | Service type | `ref.service_type_rule` |
| 7 | Plausibility (fits on one truck?) | `TRUCK_LDM`, `TRUCK_MAX_KG` |
| 8 | Price lines (base freight, diesel, toll, extras) | `ref.charge_type`, `ref.service_level` (prices: phase 6) |
| 9 | Compare with past shipments | `ref.history_rule`, `ref.history_weight_band` |
| 10 | Margin check and approval | `ref.margin_policy` |
| 11 | VAT | `ref.vat_rate` |
| 12 | Quote document | `ref.quote_settings`, `ref.quote_terms`, `ref.company_profile` |

## Conversion factors (`ref.conversion_rule`)

| Code | Value | Unit | Status | Meaning | Used in step | Example | Confirms |
|---|---|---|---|---|---|---|---|
| `CBM_TO_KG` | 250 | kg/m3 | ASSUMPTION | Each cubic metre counts as this many kg (volume weight) | 2 | 1.2 x 0.8 x 1.5 m = 1.44 m3 x 4 = 5.76 m3 -> 1,440 kg | Pricing |
| `LDM_TO_KG` | 1500 | kg/ldm | ASSUMPTION | Each loading metre counts as this many kg | 4 | 1.6 ldm x 1,500 = 2,400 kg | Pricing |
| `LDM_DIVISOR` | 2.4 | m | ASSUMPTION | Inner truck width; floor area / 2.4 = loading metres | 3 | 1.2 x 0.8 / 2.4 = 0.4 ldm per pallet; x 4 = 1.6 ldm | Pricing with operations |
| `STACKABLE_LDM_FACTOR` | 0.5 | factor | ASSUMPTION | Loading metres of stackable goods are multiplied by this | 3 | if stackable: 1.6 x 0.5 = 0.8 ldm (not used: not stackable) | Pricing with operations |
| `GROUPAGE_ROUND_KG` | 100 | kg | ASSUMPTION | Groupage chargeable weight is rounded up to a multiple of this | 5 | 2,400 kg stays 2,400 (2,350 would become 2,400) | Pricing |
| `TRUCK_LDM` | 13.6 | ldm | ASSUMPTION | Loading metres of a full standard trailer | 7 | 1.6 <= 13.6: fits | Operations via pricing |
| `TRUCK_MAX_KG` | 24000 | kg | ASSUMPTION | Maximum payload of a full truck | 7 | 2,400 <= 24,000: fits | Operations via pricing |
| `DETOUR_FACTOR` | 1.25 | factor | ASSUMPTION | Road km = straight-line km between postcode centroids x this factor | 0 | 20457 -> 80331: 611.250 km x 1.25 = 764 km (real about 775) | Pricing |
| `MIN_DISTANCE_KM` | 5 | km | ASSUMPTION | Smallest distance charged (same or neighbouring postcodes) | 0 | 20457 -> 20457: 0 km -> 5 km | Pricing |

**Added in phase 7** (pricing engine steps in [pricing_rules.md](pricing_rules.md); all valid from 2024-01-01 so the history can be re-priced, decision 80):

| Code | Value | Unit | Status | Meaning | Pricing step | Example | Confirms |
|---|---|---|---|---|---|---|---|
| `BREAK_WEIGHT_ENABLED` | 0 | flag | ASSUMPTION | 1 = charge the next bracket's first weight when cheaper (break weight) | 7 | off: 2,500 kg = 395.00; on: 2,600 kg x 15.10 = 392.60 | Pricing |
| `VEHICLE_7_5T_MAX_KG` / `_LDM` | 2,500 / 6 | kg / ldm | ASSUMPTION | Largest load of a 7.5 t truck (full truck orders) | 4 | 800 kg, 2.4 ldm dedicated -> 7.5t | Operations |
| `VEHICLE_12T_MAX_KG` / `_LDM` | 5,000 / 7.2 | kg / ldm | ASSUMPTION | Largest load of a 12 t truck | 4 | 4,000 kg, 7 ldm -> 12t | Operations |
| `TOLL_KM_SHARE` | 0.9 | factor | ASSUMPTION | Share of road km on toll roads (full truck without contract) | 11 | 764 km x 0.9 x 34.80 ct = 239.28 | Pricing |
| `TOLL_CO2_CLASS` | 1 | class | ASSUMPTION | CO2 class of our trucks in the toll table | 11 | 40t, class 1: 34.80 ct/km | Operations |
| `REVIEW_ZONE_EDGE_KM` | 15 | km | ASSUMPTION | PLZ3 area location this close to a zone edge -> review | 5 | 790 km is 10 km from 800 -> review | Pricing |
| `PART_LOAD_COST_FACTOR` | 1.15 | factor | ASSUMPTION | Part load cost = 40 t cost/km x km x ldm / 13.6 x factor | 13 | 4 ldm, 764 km: 1.13 x 764 x 4 / 13.6 x 1.15 | Operations |
| `MAX_LENGTH_CM` / `MAX_WIDTH_CM` / `MAX_HEIGHT_CM` | 1,360 / 245 / 270 | cm | ASSUMPTION | Largest package accepted (typing errors) | 1 | 120 x 80 x 150: fine | Operations |
| `MAX_UNIT_WEIGHT_KG` | 10,000 | kg | ASSUMPTION | Heaviest single package accepted | 1 | 362.5 kg per pallet: fine | Operations |

**Chargeable weight of the example:** max(1,450 real; 1,440 volume; 2,400 ldm) = **2,400 kg**.

## Zone bands (`ref.zone_band`, tariff STANDARD)

| Zone | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| Road km (upper value included) | 0-100 | 101-200 | 201-300 | 301-400 | 401-500 | 501-650 | 651-800 | over 800 |

Status ASSUMPTION, confirms: pricing. **Used in step 0:** a shipment gets its zone by the
relation rule: one end in the depot catchment (PLZ2 20-25) -> zone map entry of the other
end's area; both ends -> zone 1; neither -> band of its own road km.
Example: 20457 -> 80331 = zone map entry of area 80 (756 km from the depot) = **zone 7**.
Details: [geography.md](geography.md).

## Geography lists

| List | Content | Status | Confirms |
|---|---|---|---|
| `ref.depot` | HAM, Depot Hamburg, 22113 | - | Management |
| `ref.depot_catchment` | HAM serves PLZ2 20-25 directly | ASSUMPTION | Operations via pricing |
| `ref.tariff_zone_map` | zone of each of the 96 PLZ2 areas from the depot (generated once) | follows the bands | Pricing (part of the price list) |
| `ref.island_postcode` | 40 island postcodes; surcharge only where a ferry is needed | ASSUMPTION | Operations via pricing |

## Service types (`ref.service_type_rule`)

| Service type | Max chargeable kg | Max ldm | Priority | Status | Confirms |
|---|---|---|---|---|---|
| GROUPAGE | 3,000 | 6 | 1 | ASSUMPTION | Pricing |
| PART_LOAD | 15,000 | 11 | 2 | ASSUMPTION | Pricing |
| FTL | 24,000 | 13.6 | 3 | ASSUMPTION | Operations via pricing |

**Used in step 6:** the engine tries priority 1 first and takes the first type whose
limits the shipment fits (both kg and ldm). Example: 2,400 kg and 1.6 ldm -> **GROUPAGE**.
Larger than FTL -> the request goes to the review queue.

## Margin policy (`ref.margin_policy`)

| Service type | Min margin | Auto-quote up to (gross) | Approval by | Status | Confirms |
|---|---|---|---|---|---|
| GROUPAGE | 12 % | 5,000 EUR | ANALYST | ASSUMPTION | Management |
| PART_LOAD | 10 % | 5,000 EUR | ANALYST | ASSUMPTION | Management |
| FTL | 8 % | 5,000 EUR | ANALYST | ASSUMPTION | Management |

**Used in step 10 (engine step 16):** a quote below the minimum margin or above the
auto-quote amount (compared with the **gross** amount, decision 79) is not shown
automatically; it gets status `PENDING_APPROVAL` and waits for an analyst.
Example: a groupage quote of 410 EUR net with 9 % margin -> approval needed; the worked
example (592.76 gross, 21.0 %) is shown.

## VAT (`ref.vat_rate`)

| Country | From (incl.) | To (excl.) | Rate | Status | Source |
|---|---|---|---|---|---|
| DE | 2007-01-01 | 2020-07-01 | 19 % | CONFIRMED | para. 12 (1) UStG |
| DE | 2020-07-01 | 2021-01-01 | 16 % | CONFIRMED | temporary reduction (Zweites Corona-Steuerhilfegesetz) |
| DE | 2021-01-01 | open | 19 % | CONFIRMED | para. 12 (1) UStG |

**Used in step 11:** the rate valid on the price date. Example: 400.00 EUR net x 19 % =
76.00 EUR VAT, 476.00 EUR gross (each amount rounded half-up to cents).
Confirms: finance/tax (already confirmed by law; review on every legal change).

## Quote settings (`ref.quote_settings`)

| Key | Value | Status | Meaning | Used in step | Confirms |
|---|---|---|---|---|---|
| `validity_days` | 14 | ASSUMPTION | Quote valid until issue date + 14 days, not after the pickup date (decision 81) | 12 | Management |
| `quote_prefix` | Q | CONFIRMED | Quote ids `Q-2026-000123`; fixed by migration V007 | 12 | - |
| `currency` | EUR | CONFIRMED | Currency of all prices | all | - |
| `money_rounding` | HALF_UP_CENT | CONFIRMED | Every amount rounded half-up to cents | all | - |
| `auto_quote_enabled` | true | ASSUMPTION | Quotes inside the margin policy are shown without approval | 10 | Management |
| `guest_price_mode` | STANDARD_TARIFF_ONLY | ASSUMPTION | Users without customer account get the standard tariff only | 8 | Management |

## Historical price check (`ref.history_rule`, `ref.history_weight_band`)

| Value | Setting | Status | Meaning | Confirms |
|---|---|---|---|---|
| `rule_id` | HIST_2026B (from 2026-10-28; HIST_2026 before) | ASSUMPTION | Version of the rule | Pricing |
| `lookback_months` | 12 | ASSUMPTION | Compare with shipments of the last 12 months | Pricing |
| `min_shipments` | 5 | ASSUMPTION | Fewer comparable shipments -> `NO_HISTORY` | Pricing |
| `low_percentile` / `high_percentile` | 10 / 90 | ASSUMPTION | Normal range = middle 80 % of past prices | Pricing |
| `compare_measure` | NET_BASE_PER_100KG | ASSUMPTION | Base freight per 100 kg is compared | Pricing |

**Size bands** (`(from, to]`: over `from`, up to and including `to`):

| Service type | Measure | Bands |
|---|---|---|
| GROUPAGE | kg | 0-500, 500-750, 750-1000, 1000-1500, 1500-2000, 2000-2500, 2500-3000 (from 500 kg = the price brackets, decision 91; HIST_2026 had one band 500-1000) |
| PART_LOAD | ldm | 0-8, 8-10, 10-11 (decided 2026-10-26: a part load can be under 6 ldm when over 3000 kg) |
| FTL | ldm | one band, no upper limit |

**Used in step 9 (engine step 15):** the new price per 100 kg is compared with p10 and
p90 of past shipments on the same lane and band: `WITHIN`, `ABOVE`, `BELOW` or
`NO_HISTORY`. The customer's own band compares the net price after discount; the band of
all customers compares the price in standard-list terms (base before discount x standard
price / price of the list used) with past prices converted the same way (decision 90).
Example: 2,400 kg falls into the band 2000-2500 kg; 14.54 lies between 13.90 and 15.40.

## Company profile (`ref.company_profile`)
From `config/company.yaml` (the only place the company name is written): name (placeholder), address,
VAT id, contact e-mail, logo path; phone, website, register, managing director and bank
details are still empty. Used in step 12 (letterhead and footer). Confirms: management.

## Quote terms (`ref.quote_terms`)
Eight terms in German and English (net prices plus VAT; recalculation if the data
differs; diesel floater of the month before pickup; validity; ADSp latest version;
insurance only on request; waiting time and extras per price list; payment terms per
contract). Status: **draft, needs legal review**. Used in step 12. Confirms: legal.

## Reference lists (dbt seeds in `ref`)

| Seed | Rows | Content | Used in step | Open points (confirms) |
|---|---|---|---|---|
| `charge_type` | 16 | Charge codes with German/English names, category, VAT flag, order on the quote | 8, 11, 12 | VAT on `INSURANCE` assumed applicable as ancillary service (tax advisor) |
| `charge_alias` | 63 | Spellings of charges in documents -> charge code | 1 | "Hebebühne" without detail mapped to delivery (pricing) |
| `packaging_type` | 7 | EUP 120x80, HALF_PAL 80x60, IND_PAL 120x100, GITTERBOX 124x83, ONE_WAY 120x80, CARTON, OTHER | 1, 3 | max height 220 cm, tare weights (operations via pricing) |
| `packaging_alias` | 23 | Spellings of packaging -> packaging code | 1 | "Colli" mapped to CARTON (pricing) |
| `service_level` | 4 | STANDARD, EXPRESS, FIXED_DAY, FIXED_TIME with transit days and extra charge | 8 | transit days (operations via pricing) |
| `vehicle_toll_class` | 3 | 7.5t, 12t, 40t -> weight and axle class of the toll table (phase 7) | 11 (engine) | classes of our trucks (operations) |
