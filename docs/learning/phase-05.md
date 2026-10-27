# Phase 5 study notes: synthetic data

## The big picture
Phase 5 builds a whole invented freight company on disk: its customer lists, contracts,
price lists, rates, two years of shipments and a year of invoices, written the way real
systems write them (different formats, old and new systems, typing errors). Next to the
messy files it writes the **ground truth**: what the files should say when cleaned.

```
config.yaml (seed, reference date, counts)
   + ref.postal_code, zone map, rules (database)
      -> data_generator (one module per source, reference pricer)
         -> data/raw/synthetic/   91 messy source files      -> phase 6 loads these
         -> data/ground_truth/    20 clean answer files      -> phases 6, 7, 8 compare
         -> expected_manifest.json (fingerprints, in Git)    -> proves reproducibility
```

Example used throughout: customer **4711**, 4 euro pallets 120 x 80 x 150 cm, 1,450 kg,
not stackable, **20457 Hamburg -> 80331 München**, pickup 2026-11-10.

## Concepts in simple words
| Concept | Meaning |
|---|---|
| Synthetic data | Invented data that behaves like real data. We have no real customers yet, and real customer data must never be in a learning project. |
| Why messy | Real files are messy: lost leading zeros, old spellings, duplicates, dates as numbers. If test data were clean, phase 6 would never learn to handle reality. |
| Ground truth | The correct answer for every file. Without it a test can only say "something was loaded", not "the right thing was loaded". |
| Planted issue | A deliberate error in a file, written down with its location and the correct value (`planted_issues.csv`). |
| Random seed | The start number of a random number generator. Same seed = same "random" numbers = same files. |
| Reference date | The generator's "today" (2026-10-31). It never asks the computer clock, so the files are the same next year. |
| Byte-for-byte reproducible | Two runs give files that are identical down to every byte; checked with SHA-256 fingerprints. |
| SHA-256 | A 64-character fingerprint of a file. One changed byte gives a completely different fingerprint. |
| Manifest | The list of expected fingerprints, sizes and row counts (`expected_manifest.json`). |
| Reference pricer | A second, simple implementation of the pricing rules. The real engine (phase 7) must agree with it. |
| Noise | Small random deviations (±6 %) on prices, because real invoices are never exactly the list price. |
| Percentile (p10, median, p90) | Sort the prices; p10 is the value 10 % of the way up, the median is the middle, p90 is 90 % of the way up. "Linear" means: between two values, interpolate. |
| Log-normal | A distribution with many small and few large values, like shipment weights. |
| Fixed width | A text file where each column has a fixed number of characters instead of a separator. Old systems write such files. |
| cp1252 | The old Windows character encoding; ä, ö, ü are single bytes that differ from UTF-8. |

## How phases 6, 7 and 8 use the files
- **Phase 6** loads every file into `bronze`, cleans it into `silver`/`ref`, and compares
  its result with the ground truth. Each planted issue must be fixed or sent to review.
- **Phase 7** prices requests with the real engine and must match `example_expected.csv`
  (498.12 EUR net for the example) and the history statistics.
- **Phase 8** builds test requests around the example and the history lanes.

## Step 1: prerequisites and plan
- Checked: branch `phase-05-synthetic-data`, phase 4 merged, database running, migrations
  and rules in sync, 138 tests and dbt build passing.
- Installed and pinned: `openpyxl`, `python-docx`, `pypdf` (runtime, phase 6 reads these
  formats too); `Faker`, `reportlab`, `numpy`, `holidays` (development only, for the
  generator and its tests).
- `data/ground_truth/` added to `.gitignore` (`data/raw/*` was already ignored).
- Package `data_generator/`: `config.yaml`, `common.py` (seeds, money, German number
  format, file writers, fixed metadata, name guard), `reference.py` (reads postcodes,
  zone map, rules from the database), `model.py` (records), `pricing_reference.py`.

## Steps 2-8: the sources
| Step | Module | Files | Notable |
|---|---|---|---|
| 2 | `customers.py` | ERP CSV, old fixed-width file | 40 customers, 2-4 spellings each, 4711 = Elbkante Industrietechnik GmbH, 20457 Hamburg |
| 3 | `contracts.py` | 36 docx, 4 pdf | wording variants; 4711: 6 % in 2025, 8 % in 2026, floater, toll 9.5 % |
| 4 | `tariffs.py` | 7 xlsx | standard 2025/2026 (zone 7, 2001-2500 kg = 15.80), 5 customer layouts, group list |
| 5 | `rates.py`, `surcharges.py`, `diesel.py`, `toll.py`, `costs.py` | 6 files | October 2026 diesel = 1.620 -> 11.5 %; SUB1 cost 11.90 |
| 6 | `shipments.py` | 24 monthly files | 8,000 shipments, 14 example-lane shipments with fixed prices |
| 7 | `invoices.py` | 12 monthly files | 4 % of lines deviate on purpose |
| 8 | `ground_truth.py`, `manifest.py`, `cli.py` | 20 ground truth files, manifest | lane statistics, example, planted issues |

## Commands
```powershell
python -m data_generator.cli generate                 # all files, about 10 s
python -m data_generator.cli generate --source diesel # one source
python -m data_generator.cli verify                   # compare with the manifest
python -m data_generator.cli update-manifest          # after a deliberate change
pytest tests/synthetic -m db                          # 27 generator tests
```

## The example traced through the files
| Value | File where you can find it |
|---|---|
| Zone 7 | `tariffs/standard_groupage.xlsx`, sheet "Zonen", PLZ 80 |
| 15.80 per 100 kg | same file, sheet "Tarif 2026", row 2001-2500, column Zone 7 |
| Base 379.20 | 15.80 x 2,400 / 100 |
| Discount 8 % = 30.34 | `contracts/contract_4711_2026.docx`, § 3 ("8 v.H. Rabatt") |
| Diesel 11.5 % = 40.12 | `diesel/diesel_index_monthly.csv` (2026-10 = 1,620) and `diesel_floater_bands.csv` (1,60-1,65 = 11,50) |
| Toll 9.5 % = 33.14 | contract § 5 |
| Avis 15.00, tail lift 25.00, pallets 4 x 4.50 = 18.00, insurance 18.00 | `surcharges/surcharge_catalogue.xlsx`, "Zuschläge 2026" |
| Net 498.12, VAT 94.64, gross 592.76 | `data/ground_truth/example_expected.csv` |
| Cost 393.37 (11.90 x 24 = 285.60 + diesel 32.84 + toll 27.13 + 5.00 + 18.00 + 14.00 + 10.80) | `costs/subcontractor_costs.xlsx`, sheet "SUB1 Stückgut 2026" and "Nebenkosten" |
| History 13.90 / 14.60 / 15.40 | the 14 rows with `is_example_lane = true` in `shipments_clean.csv`; `lane_history_expected.csv` |

Percentiles by hand (14 sorted values, positions 0-13): p10 at position 1.3 = 13.90 +
0.3 x (13.90 - 13.90) = 13.90; median at 6.5 = (14.60 + 14.60) / 2 = 14.60; p90 at 11.7 =
15.40 + 0.7 x (15.40 - 15.40) = 15.40. 14.54 lies between 13.90 and 15.40: **WITHIN**.

## Why the 14 example prices are exempt from the ±6 % check
The highest the noise can make a 2026 price is 15.80 x 1.06 = 16.75 base per 100 kg;
after the 8 % discount that is 15.41 net. The agreed value 15.60 is above it, so the
lane is priced from its fixed values instead (decision 50).

## Common errors and fixes
| Error | Fix |
|---|---|
| Office files differ on every run | they contain save timestamps; `normalize_zip` and fixed core properties make them identical |
| A word in the word list is also an unlocated place name in GeoNames | the phase 4 test `test_no_organisation_name_in_committed_files` caught it; the word was replaced, data regenerated, manifest updated (do not quote such names in documents either) |
| Fixed-width value longer than the column | now an error instead of silently cut; the extras column was widened |
| Old service codes "FIXE" for both Fixtag and Fixzeit | own codes STD, EXP, FTG, FZT |
| Files edited with Python `write_text` got CRLF line endings on Windows | write bytes or pass `newline="\n"`; `.gitattributes` normalises on commit anyway |
| `verify` reports different files after a GeoNames refresh | expected: postcodes changed; regenerate, check, `update-manifest` (decision 53) |

## 10 questions to answer about phase 5
1. Why do we generate messy files instead of clean ones, and what is the ground truth for?
2. What do the seed and the reference date each guarantee? What would break without the reference date?
3. How can you prove that two runs produced identical files? What is in the manifest?
4. Why do Word and Excel files need special treatment to be byte-identical?
5. Why is the reference pricer written separately from the pricing engine?
6. Trace the example: where do 379.20, 30.34, 40.12 and 33.14 come from (file and cell)?
7. Calculate p10, median and p90 of the 14 lane prices by hand. Why is the result WITHIN?
8. Which diesel month applies to a shipment on 2026-11-10, and which band does 1.65 belong to?
9. Name five planted shipment issues and how phase 6 should handle each.
10. Why are the generated files not committed to Git, and what must you do after a GeoNames refresh?

## Follow-up after review (2026-10-27)
| Change | Why | How it was done | How to verify |
|---|---|---|---|
| Business rules valid from 2024-01-01 instead of 2026-01-01 (decision 54) | The history starts 2024-11-01; a price must use rules valid on its date (decision 19) | 17 `valid_from` values in `config/business_rules.yaml`, reason in each `source_note`; `python scripts\load_business_rules.py --dry-run` showed 47 refused changes; checked that `quote.quote` and `quote.rfq` are empty; then loaded once with `--allow-history-change` | `test_every_rule_has_exactly_one_valid_row_on_every_shipment_date` |
| 2025 price files valid from 2024-11-01 (decision 46) | November-December 2024 shipments were priced with a list that started on 2025-01-01 | `price_versions` in `data_generator/config.yaml`; files now say "gültig vom 01.11.2024 bis 31.12.2025"; the pricer no longer falls back to the earliest version, it stops if not exactly one version is valid | `test_every_shipment_uses_a_price_list_valid_on_its_date`, `test_2025_files_say_valid_from_1_november_2024` |
| Express = 35 % of the net freight after discount (decision 48) | Same basis as diesel and toll | one line in `pricing_reference.py`, catalogue basis "Nettofracht" | `test_express_is_35_percent_of_the_net_freight` |
| Subcontractor by delivery area (decision 49) | Clear, simple rule | `subcontractor_for` uses the delivery postcode | `test_subcontractor_is_chosen_by_the_delivery_area` |

**What `--allow-history-change` means:** the loader normally refuses to change a rule
version whose start date has passed, because quotes calculated with it must stay
recalculable. Here no quote existed, so the change could not alter any price already
given. It is a one-time correction, not the normal way to change a rule
(`docs/how_to_change_a_rule.md`).

**Why the old tests changed:** three phase 3 tests edit a copy of the YAML by searching
for the text `valid_from: 2026-01-01`; they now search for `2024-01-01`. Their logic is
unchanged.

The worked example is unchanged (no express, delivery area 8 = SUB1 as before): net
498.12, cost 393.37, history 13.90 / 14.60 / 15.40, WITHIN.

11. Why was it safe to change rule versions "in use" this time, and when would it not be?
12. Which shipments changed price through the express rule, and why did the example not change?
