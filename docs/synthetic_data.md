# Synthetic data

The generator in `data_generator/` writes the source files a freight company would have
(customer lists, contracts, price lists, rates, shipment history, invoices), with the
typical mess of real files, plus the **ground truth**: the clean, correct content of
every file. Phase 6 loads the messy files and must arrive at the ground truth; phase 7
must price like the reference pricer; phase 8 uses the example and the history.

No real customer, person or company appears. The only company name is the placeholder
from `config/company.yaml`.

## How to run

```powershell
python -m data_generator.cli generate                   # everything (about 10 s)
python -m data_generator.cli generate --source tariffs  # one source only
python -m data_generator.cli verify                     # files on disk = manifest?
python -m data_generator.cli update-manifest            # after a deliberate change
pytest tests/synthetic -m db                            # the generator tests
```

The database must be running: postcodes, zones and rules are read from it.
Sources: `customers`, `contracts`, `tariffs`, `rates`, `surcharges`, `diesel`, `toll`,
`costs`, `shipments`, `invoices`, `ground_truth`.

## Settings

All settings are in `data_generator/config.yaml`: reference date **2026-10-31** ("today"
for the generator), seed **20261031**, history 2024-11-01 to 2026-10-31, counts, mixes,
noise and the number of each planted issue. Same settings + same postcode load = the same
bytes in every file (decisions 41-43, 53). `data_generator/expected_manifest.json` holds
SHA-256, size and row count of every file.

## Output

Source files in `data/raw/synthetic/` (122 files: 91 of phase 5 + 31 of the 2027 update),
ground truth in `data/ground_truth/` (20 files). Both folders are git-ignored.

| Source | Files | Format | Description |
|---|---|---|---|
| customers | `customers/customers_erp.csv`, `customers/customers_legacy.txt` | CSV UTF-8 `;` / fixed width cp1252 | 40 customers: 36 in the new ERP export, 30 in the old system (4 only there) — [details](sources/customers.md) |
| contracts | `contracts/contract_<no>_<year>.docx` (66), `.pdf` (4) | Word, text PDF | 40 framework agreements of 34 customers + 30 renewals for 2027 — [details](sources/contracts.md) |
| tariffs | `tariffs/standard_groupage.xlsx`, `customer_<no>.xlsx` (5), `group_retail_partners.xlsx` | Excel | groupage price lists — [details](sources/tariffs.md) |
| rates | `rates/ftl_part_load.xlsx` | Excel | FTL per km, part load per ldm — [details](sources/rates.md) |
| surcharges | `surcharges/surcharge_catalogue.xlsx` | Excel | surcharge list 2025, 2026 and 2027 — [details](sources/surcharges.md) |
| diesel | `diesel/diesel_index_monthly.csv`, `diesel/diesel_floater_bands.csv` | CSV | monthly diesel price, floater bands — [details](sources/diesel.md) |
| toll | `toll/toll_rates_2026.pdf`, `toll/toll_rates_2027.pdf` | text PDF | toll rates per km (synthetic) — [details](sources/toll.md) |
| costs | `costs/subcontractor_costs.xlsx` | Excel | purchase prices of 3 subcontractors — [details](sources/costs.md) |
| shipments | `shipments/shipments_2024-11.txt` ... `2025-04.txt`, `shipments_2025-05.csv` ... `2026-10.csv` | fixed width cp1252 / CSV | 8,000 shipments in 24 monthly files — [details](sources/shipments.md) |
| invoices | `invoices/invoices_2025-11.csv` ... `2026-10.csv` | CSV | one line per shipment, last 12 months — [details](sources/invoices.md) |

## Ground truth (`data/ground_truth/`)

Plain CSV: UTF-8, comma, ISO dates, dot decimals, LF. Validity always `[valid_from, valid_to)`.

| File | Content |
|---|---|
| `customers.csv`, `customer_aliases.csv` | clean master data; every spelling found in the files -> customer number |
| `contracts.csv` | contract periods, price basis, discount, diesel and toll terms |
| `tariffs.csv`, `tariff_lines.csv` | price lists and every price (zone, kg bracket `(from, to]`, unit) |
| `ftl_rates.csv`, `part_load_rates.csv` | FTL and part load rates |
| `surcharge_rules.csv` | surcharges with `calc_method` (PCT_NET_FREIGHT, PER_SHIPMENT, PER_STOP, PER_PALLET, PER_100KG, PCT_GOODS_VALUE, PER_STARTED_HOUR) |
| `diesel_index.csv`, `floater_bands.csv` | diesel price per month; bands (from included, to excluded) |
| `toll_rates.csv` | toll table as data |
| `subcontractors.csv`, `cost_rates.csv`, `ftl_costs.csv`, `cost_extras.csv` | cost side |
| `shipments_clean.csv` | every shipment once, with list price, charged price, all amounts, cost, odd-price flag |
| `invoices_clean.csv` | invoice lines with the correct and the invoiced net amount |
| `lane_history_expected.csv` | p10 / median / p90 of net base freight per 100 kg per customer (and for all customers), PLZ2 pair, service type and weight band; last 12 months; only groups with at least 5 shipments; odd prices excluded; `list_p10/list_median/list_p90` of the standard-list equivalents (decision 90); 137 rows with the bands of rule `HIST_2026B` (decision 91; 158 with the old 500-1000 kg band) |
| `example_expected.csv` | the worked example, every intermediate value |
| `planted_issues.csv` | every deliberate problem: file, line or cell, type, original value, correct value, expected handling |

## The worked example

Customer **4711** (Elbkante Industrietechnik GmbH, 20457 Hamburg, INDUSTRY), 4 euro
pallets 120 x 80 x 150 cm, 1,450 kg, not stackable, 20457 Hamburg -> 80331 München,
pickup 2026-11-10, with Avis, tail lift at delivery, pallet exchange and insurance for
18,000 EUR goods value.

| Step | Value | Where it comes from |
|---|---|---|
| Chargeable weight | 2,400 kg | max(1,450; 5.76 m³ x 250 = 1,440; 1.6 ldm x 1,500 = 2,400) |
| Zone | 7 (764 road km) | zone map, PLZ2 80 (phase 4) |
| Base freight | 379.20 | `standard_groupage.xlsx`, sheet "Tarif 2026", 2001-2500 kg, zone 7: 15.80 x 24 |
| Discount 8 % | -30.34 | `contract_4711_2026.docx` ("8 v.H.") |
| Net base freight | 348.86 | |
| Diesel 11.5 % | 40.12 | index October 2026 = 1.620 (`diesel_index_monthly.csv`), band 1.60-1.65 (`diesel_floater_bands.csv`) |
| Toll 9.5 % | 33.14 | contract: 9.5 % of net freight |
| Avis | 15.00 | `surcharge_catalogue.xlsx`, "Zuschläge 2026" |
| Tail lift (delivery) | 25.00 | catalogue |
| Pallet exchange 4 x 4.50 | 18.00 | catalogue |
| Insurance 0.10 % of 18,000 | 18.00 | catalogue (minimum 10.00) |
| **Net total** | **498.12** | |
| VAT 19 % / gross | 94.64 / **592.76** | |
| Cost | 393.37 | SUB1: 11.90 x 24 = 285.60; diesel 32.84; toll 27.13; Avis 5.00; tail lift 18.00; pallets 14.00; insurance 10.80 |
| Margin | 21.0 % | (498.12 - 393.37) / 498.12 |
| Net base per 100 kg | 14.54 | 348.86 / 24 |
| History | 13.90 / 14.60 / 15.40, n = 14 -> **WITHIN** | the 14 example-lane shipments of 4711 |

## Price history

About 8,000 shipments (6,790 groupage, 961 part load, 249 FTL). 70 % leave the depot
catchment (PLZ2 20-25) for all of Germany, 20 % come into it, 10 % run between other
areas; each customer has 3-5 favourite destination areas. Weights are log-normal within
the service limits. Fewer shipments in August, more in October-December, 5 % growth per
year, no Sundays and no German public holidays (`holidays` package), few Saturdays.
Each shipment is priced with the reference pricer and the versions valid on its date
(decisions 45-49), then the base freight gets ±6 % noise. Business rules are valid from
2024-01-01 (decision 54) and the 2025 price files from 2024-11-01 (decision 46), so every
shipment uses rules and prices valid on its date; the pricer stops if it finds none or
two. Express is 35 % of the net freight after discount; the subcontractor is chosen by
the delivery area. 1 % have odd prices (half,
double, or the price of a zone two steps away).

## Planted issues

| Source | Issue (count) |
|---|---|
| customers | lost leading zero in the postcode (2), "D-" prefix (1), duplicate row (1), trailing space in a name (1); different spellings in the old system |
| contracts | typo in the customer number (1), validity only "für das Jahr 2026" (1), discount only in a table (1); varying wording |
| tariffs | bracket gap 1501-1999 / 2001-2500 (1), "auf Anfrage" instead of a price (1), overlapping validity "gültig ab 01.12.2025" (1); five different layouts |
| shipments | duplicate in two monthly files (15), weight x 10 (15), zero weight (10), non-existent postcode (10), lost leading zero (15), unknown charge "Messezuschlag" (10), Excel day number as date (10), missing ldm (15), negative extra (10), odd prices (80) |
| invoices | forgotten discount, surcharge charged twice, manual reduction of 10 % (163 lines, 4 %) |

All are listed in `planted_issues.csv`. The tests read every file back and prove that
each deviation from the clean data is logged there.

## Yearly price update 2027 (phase 8)

Practice of the yearly price update (runbook, "Yearly price update"). Settings:
`price_versions` "2027" (2027-01-01 to 2028-01-01, files say "gültig vom 01.01.2027 bis
31.12.2027") and the block `year_2027` in `data_generator/config.yaml`. Every 2027 value
is derived from the version valid on 31.12.2026, with its own random streams
(`tariffs-2027`, `contracts-2027`), so no 2025/2026 value, no shipment, no invoice and
neither `example_expected.csv` nor `lane_history_expected.csv` changed.

| What | 2027 rule | Where |
|---|---|---|
| Standard price list | 2026 x 1.03 (zone 7, 2001-2500 kg: 15.80 -> 16.27) | new sheet "Tarif 2027" in `standard_groupage.xlsx` |
| Customer lists (5) and group list | 2026 x 1.02-1.04 per list; the 2026 "auf Anfrage" cell gets a price | new sheet "KT-<no> 2027" / "Verbandstarif 2027" |
| FTL and part load rates | 2026 x 1.03 (not in the original brief; the checklist needs every rate) | new sheets "FTL 2027", "Teilladung 2027" |
| Surcharge catalogue | unchanged except Avis 16.00 | new sheet "Zuschläge 2027" |
| Cost rates | groupage and FTL cost 2026 x 1.025 (zone 7, 2001-2500 kg SUB1: 11.90 -> 12.20), extras x 1.025, insurance premium % unchanged | new sheets "SUB<n> Stückgut 2027", rows in "FTL Kosten" and "Nebenkosten" |
| Toll table | values unchanged | new file `toll_rates_2027.pdf` |
| Contracts | 30 renewals with unchanged terms (4711: 8 %); **no 2027 contract for 3935, 4800, 5136, 5804** | new files `contract_<no>_2027.docx` |
| Diesel index | no new months: January 2027 uses October 2026 (`DIESEL_PROVISIONAL`) | - |

What changed after regeneration, and why:
- **31 new files** (30 contracts, the 2027 toll PDF): loaded as version 1 of new logical files.
- **10 changed workbooks** (standard, 5 customer, group price lists, surcharges, rates,
  costs): a new sheet changes the file bytes, so the SHA-256 changes; the pipeline loads
  them as **version 2** of the same logical file (re-delivery, decision 56). Their old
  sheets are still inside, so version 2 replaces 2025 and 2026 as well. Since decision 92
  a workbook with only the 2027 sheet would also have kept 2025 and 2026 (a newer version
  replaces only the periods it contains).
- **10 ground truth tables** gained 2027 rows (tariffs, tariff lines, rates, surcharges,
  costs, contracts, toll); reconciliation: 2,954 of 2,954 reference rows (before 1,903); 2,979 since phase 12,
  when the toll rates of both years are compared (before only one year per key).
- The worked example with pickup 2027-01-12: base 16.27 x 24 = 390.48, Avis 16.00, net
  511.68, gross 608.90, cost 403.03, margin 21.2 %, SHOWN, warning DIESEL_PROVISIONAL.

## How later phases use the data

- **Phase 6:** load every file into `bronze`, clean into `silver` and `ref`, and compare
  the result with the ground truth tables; every planted issue must be fixed or sent to
  review as `expected_handling` says.
- **Phase 7:** the pricing engine must give the values of `example_expected.csv` and the
  prices of `shipments_clean.csv` (`list_base_freight` and the surcharges); lane
  statistics must match `lane_history_expected.csv`.
- **Phase 8:** the 2027 versions above; acceptance requests built around the example
  and the history lanes (`tests/acceptance/`).

## Assumptions

Listed as decisions 41-53 in `docs/decisions.md` and as questions in
`docs/open_questions.md` ("Synthetic data (phase 5)").
