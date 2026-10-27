# Phase 6 study notes: ingestion, data quality and reference data

## The big picture
Phase 6 turns the 91 messy source files of phase 5 into trusted reference tables that
the pricing engine (phase 7) can rely on, and proves it against the ground truth.

```
data/raw/synthetic/*  --load-->  bronze raw (rows, cells, paragraphs, exactly as received)
                      --extract-->  bronze.extracted_* (values located, still text)
                      --dbt-->  silver (typed, checked, matched, dq_status)
                      --dbt-->  ref (only OK and WARN rows; what phase 7 reads)
                      --reconcile-->  docs/reports/phase-06-reconciliation.md
```

Example used throughout: customer **4711** (Elbkante Industrietechnik GmbH, 20457
Hamburg), 2026 contract with **8 %** discount, standard price list 2026 **zone 7,
2001-2500 kg = 15.80** per 100 kg, history band **13.90 / 14.60 / 15.40, n = 14**.

## Concepts in simple words
| Concept | Meaning |
|---|---|
| Load | Copy a file into bronze exactly as it is: rows of CSV and fixed-width files, every Excel cell, every Word paragraph, PDF line and table cell. |
| Extract | Python finds where values sit in a layout (which row holds the zones, where a table ends) and copies them, still as text, into `bronze.extracted_*`. |
| Clean | dbt turns text into numbers, dates and codes, checks them and links names to customers (silver). |
| Publish | dbt copies only trusted rows (OK, WARN) into the `ref` tables. |
| Reconcile | A script compares the results with `data/ground_truth` and writes a report. |
| Bronze is never changed | Bronze is the proof of what we received. A wrong rule is fixed in dbt and silver is rebuilt from the same bronze rows; a corrected file arrives as a new version next to the old one. |
| Python locates, dbt interprets | Reading a file layout is file handling (Python). What "15,80", "bis 31.12.2026" or "8 v.H." mean is a business rule (dbt SQL: visible, tested, documented in one place). |
| Lineage | Every value can be traced to its origin: file, version, sheet and cell (or paragraph), load id. |
| Idempotency | Running the pipeline twice gives the same result; an already loaded file (same SHA-256) is skipped. |
| Data quality flags | `dq_status` OK / WARN (corrected with confidence, e.g. `7389` -> `07389`) / ERROR (cannot be trusted, e.g. weight 0) and the list `dq_reasons`. ERROR rows stay in silver, never reach ref, and go to the review queue. |
| Fuzzy matching | Comparing names by their three-letter pieces (`pg_trgm`), similarity 0-1: >= 0.85 automatic, 0.60-0.85 review, below 0.60 unmatched. |
| SCD2 snapshot | When customer data changes, the old row is closed (`valid_to`) and a new one opens; the history of the customer master is kept. |
| Percentiles | p10 / median / p90 of past prices on a lane: 10 % of prices are below p10, half below the median, 90 % below p90. |
| Outliers | A price far from the typical one; rule: more than 3 x MAD (median absolute deviation) from the lane median. Kept in the detail table with a reason, not used for percentiles. |

## How phase 7 reads the ref tables
Contract valid on the pickup date (`ref.customer_contract`) -> the price list it names,
valid on that date (`ref.tariff`, `ref.tariff_line`) -> surcharges
(`ref.surcharge_rule`), diesel band (`ref.diesel_index`, `ref.diesel_floater_band`) ->
comparison with `ref.lane_price_history`.

## Step 1: prerequisites and inventory
- Phase 5 merged on `main` (`d1d64a1`) with the review fixes (rules from 2024-01-01,
  2025 lists from 2024-11-01, express after discount); new branch
  `phase-06-ingestion-dbt`.
- Checks: Python 3.12.10, `python -m data_generator.cli verify` OK, rules in sync,
  migrations V001-V013 applied, 172 tests pass.
- Inventory: 91 files: contracts 40 (36 docx, 4 pdf, 1.3 MB), shipments 24 (6 txt,
  18 csv, 1.6 MB), invoices 12 csv, tariffs 7 xlsx, customers 2 (csv, txt), diesel 2
  csv, rates, surcharges, costs (xlsx) and toll (pdf) 1 each; plus the GeoNames
  `DE.zip` from phase 4.
- New package `pdfplumber==0.11.10` (runtime): reads PDFs with the position of each
  word and rebuilds tables from drawn lines (toll table). `pypdf` gives only flowing text.

## Step 2: bronze design and migrations
**Why:** the phase 2 bronze tables had one text column per field. That fits row files
(CSV, fixed width) but cannot hold every cell of an Excel price list or every paragraph
of a contract. Applied migrations are never edited, so the changes are new migrations.

| Migration | What it does |
|---|---|
| V014 | `ops.load_log` gets logical file identity (`source_name`, `logical_key`, `file_version`, `file_size`, `number_locale`, `reader`, `finished_ts`) and the status `UNKNOWN_FILE`; view `ops.v_file_version` marks the latest version; new `ops.extraction_log`; `ops.review_queue` gets a unique key (entity, entity_id, reason_code) and `last_seen_at`; grants for loaders and dbt |
| V015 | Level 1 raw: new `raw_excel_cell` (every cell), `raw_document_block` (every paragraph, line, table cell), `raw_invoice`, `raw_diesel_floater_band`; more columns in `raw_customer` and `raw_shipment_history`; five never-filled tables dropped (the migration refuses if any holds a row) |
| V016 | Level 2: 11 `extracted_*` tables, all text, with lineage (`source_ref`, `refs`) and `confidence` |

**New terms:** *grain* = what one row means ("one Excel cell"); *logical file* = the
same file in a later version ("shipments of May 2025"), unlike the physical file
(identified by its SHA-256).

**Verify:** `python scripts\migrate.py --status` (V014-V016 applied);
`pytest tests\integration` (92 passed, including the schema check against
`tests/integration/expected_schema.yaml`).

**What could go wrong:** a constraint name differs from the expected default (checked in
`pg_constraint` before writing V014); a dropped table still holds data (V015 checks first).

## Step 3: source catalogue and load framework
**Why:** every source is described once, as configuration; one generic loader reads all
of them. A new source needs a catalogue entry, not new code.

| File | Purpose |
|---|---|
| `config/sources.yaml` | 14 sources: folder, file name pattern (regular expression with named parts), logical key, reader, encoding, separator, number locale (`de` = 1.500,50), target table, column mapping |
| `config/layouts/*.yaml` | column positions of the two fixed-width files (start, width) |
| `ingestion/catalogue.py` | Pydantic model: rejects an invalid pattern, a key part the pattern does not name, a reader writing to the wrong table, an unknown column, an unknown locale, overlapping layout columns |
| `ingestion/readers.py` | `csv`, `fixed_width`, `xlsx_cells` (every non-empty cell with type, number format, merged range), `document` (Word paragraphs and tables in order; PDF lines and tables via pdfplumber), `geonames_zip`. A reader copies, it never interprets |
| `ingestion/framework.py` | discover files, SHA-256, logical key and next version, skip duplicates, read, one transaction per file with bulk `COPY`, log FAILED / UNKNOWN_FILE, summary table |
| `ingestion/cli.py` | `load` (all, `--source`, `--file`, `--dry-run`, `--data-root`), `extract`, `sources` |
| `ingestion/loaders/geonames.py` | the phase 4 command, now a thin call of the framework (source `geonames`) |

**New terms:** *regular expression* = a text pattern, e.g. `shipments_(?P<period>\d{4}-\d{2})\.csv`
matches `shipments_2025-05.csv` and names the part `2025-05` "period"; *COPY* = the
fastest way to put many rows into PostgreSQL in one go; *transaction* = all or nothing.

**Commands:**
```powershell
python -m ingestion.cli sources            # show the catalogue
python -m ingestion.cli load --dry-run     # read everything, write nothing
```
The dry run read 92 files in 6 s: 91 would be loaded (16,126 rows), GeoNames was
recognised by its SHA-256 as already loaded.

**Verify:** `pytest tests\unit\test_ingestion_catalogue.py` (18 tests: logical keys,
whole-name patterns, invalid catalogues rejected, readers keep values exactly).

**What could go wrong:** a file in a folder matches no pattern (logged UNKNOWN_FILE);
a CSV header changed (FAILED with "header does not match"); Excel has the file open
(FAILED with "open in another program or locked").

## Step 4: load everything
```powershell
python -m ingestion.cli load     # 1st run: 91 files loaded, 16,126 rows, 7.8 s
python -m ingestion.cli load     # 2nd run: 0 loaded, 92 SKIPPED_DUPLICATE, 1.3 s
```
| Source | Files | Rows |
|---|---|---|
| contracts | 40 | 984 paragraphs, lines and table cells |
| tariffs | 7 | 1,674 cells |
| costs / rates / surcharges | 1 / 1 / 1 | 1,008 / 90 / 112 cells |
| shipments (new / old layout) | 18 / 6 | 6,018 / 1,997 rows (8,000 shipments + 15 repeated) |
| invoices | 12 | 4,083 |
| customers (ERP / old system) | 1 / 1 | 37 / 30 |
| diesel index / floater bands / toll | 1 / 1 / 1 | 25 / 14 / 54 |
| geonames | 1 | skipped: loaded in phase 4 |

Example rows (exactly as in the files, all text):
- CSV row: `SN260305313 | 02.03.2026 | Schilfrand Verpackungstechnik GmbH | 21776 | 67824 | 605 kg | chargeable 1800 | zone 6 | 293,56 | -16,15 | Avis 15,00`
- Fixed-width row (old layout): `SN241200394 | 20241202 | SCHILFRAND VERPACKUNGSTECHNIK GMBH | 142,59 | 0,00 | AVIS 12,00/HB 24,15/PT 1x4,35`
- Excel cells: `Tarif 2026!A5 = "gültig vom 01.01.2026 bis 31.12.2026" (s)`, `A18 = "1501-2000" (s)`,
  `J18 = "18.83" (n, format #,##0.00)`; numbers are stored with a dot, as Excel stores them.
- Contract paragraphs (`contract_4711_2026.docx`): block 2 `Vertragsnummer: RV-2026-4711`,
  block 12 `... Haustarif 2026 ...`, block 13 `Auf die Grundfracht werden 8 v.H. Rabatt gewährt.`

**Verify in DBeaver:**
```sql
SELECT source_name, status, count(*), sum(rows_loaded)
FROM ops.load_log GROUP BY 1, 2 ORDER BY 1, 2;
SELECT * FROM ops.v_file_version WHERE logical_key = 'contract:4711_2026';
```

## Step 5: extractors
**Why:** level 1 bronze only knows "cell I19 contains 15.8". An extractor knows the
layout: the row with "Zone 1 ... Zone 8" is the zone axis, the column of "2001-2500"
labels is the weight axis, where they cross is a price, the nearest "gültig ..." above
the table is its validity. Extractors **locate and copy** (still text); they never
convert or judge (dbt does that).

| Extractor | Finds | Rows |
|---|---|---|
| `tariff` | price tables: zones as columns or rows, several tables per sheet, unit column, footnotes, minimum, validity | 9 tables, 864 prices |
| `rates` | FTL (vehicle x km band, minimum) and part load (km band) | 30 + 10 |
| `surcharge` | catalogue rows, columns found by header text | 22 |
| `cost` | subcontractors, cost grids, FTL costs, extras | 3 + 576 + 30 + 12 |
| `toll` | PDF table: weight class x CO2 class | 25 |
| `contract` | 21 text patterns + discount tables, each hit with the sentence as evidence | 320 (8 per contract) |

Every extracted row has `source_ref` and `refs` (where each value was found) and a
`confidence`. Two contract terms are below 0.9 and will go to review: "für das Jahr
2026" (contract 6334) and the discount found only in a table (contract 7131).

**Traced example (4711):**
- `contract_4711_2026.docx` block 13 "Auf die Grundfracht werden 8 v.H. Rabatt gewährt."
  -> term DISCOUNT, value "8", pattern DISCOUNT_VH, confidence 0.95.
- `standard_groupage.xlsx`, sheet "Tarif 2026": price "15.8" in **I19**, zone label "Zone 7"
  in I8, bracket "2001-2500" in A19, unit "EUR/100 kg" in B19, validity "gültig vom
  01.01.2026 bis 31.12.2026" in A5, minimum "45,00" in footnote A24.

**Commands:** `python -m ingestion.cli extract` (51 runs, 1,901 rows, 1.3 s); running it
again does nothing. A changed extractor gets a new `VERSION` and extracts again; silver
uses the newest run.

**Error met and fixed:** the first try found only 7 of 12 weight brackets: the label
pattern accepted numbers of at most three digits ("2.001" but not "2001"), so the table
seemed to end at "1001-1500". The pattern now allows any number of digits.

**Verify:** `pytest tests\unit\test_extractors.py` (13 tests on small samples: both
orientations, two tables per sheet, text prices, "auf Anfrage", empty column, footnotes,
every contract wording, PDF lines joined).

## Step 6: dbt cleaning layer (silver)
**Why:** interpretation is a business rule, so it lives in SQL that can be read, tested
and documented. Every silver row keeps its lineage (load id, file, row or cell) and gets
`dq_status` (OK / WARN / ERROR) and `dq_reasons` (array). Nothing is dropped.

**Macros** (`dbt_project/macros/parsing.sql`, tested by `tests/macros/*.sql`):

| Macro | Example |
|---|---|
| `parse_german_decimal` / `parse_number` | "1.500" -> 1500, "1.500,50" -> 1500.50, "15,80" -> 15.80; "1.5" in a German file -> NULL (never guessed) |
| `parse_cell_number` / `extracted_number` | Excel numbers ("15.8", type n) as stored; text cells ("15,02") in the file's locale; the cell type is looked up through the lineage |
| `parse_date_de` | "02.03.2026", "1.2.26" -> 2026-02-01, "2026-02-01", "20241202", Excel 45658 -> 2025-01-01, "1. Januar 2026"; "31.02.2026" -> NULL |
| `parse_percent` | "9,5 %", "5,5 Prozent", "8 v.H.", "kein" -> 0 |
| `parse_weight_range` / `parse_km_range` | "2001-2500" -> (2000, 2500], "bis 30 kg" -> to 30, "über 750 km" -> (750, open) |
| `validity_from` / `validity_to` / `convert_end_inclusive` | "gültig vom 01.01.2026 bis 31.12.2026" -> [2026-01-01, 2027-01-01) |
| `normalize_plz` | "7389" -> "07389", "D-40476" -> "40476" |
| `normalize_name` | "SCHILFRAND VERPACKUNGSTECHNIK G.M.B.H." and "Schilfrand Verpackungstechnik GmbH" -> "schilfrand verpackungstechnik" |
| `road_km` | the phase 4 distance rule in SQL (haversine x 1.25, half-up, at least 5 km) |

**Seeds added:** `charge_alias` (HB, HB Abholung, PT, FTG, FZT, EXP, Fixtag, Insel,
Gefahrgutzuschlag (ADR), Versicherungsprämie), `packaging_alias` (old codes HP, IP, GB,
KT), new `code_alias` (service type, service level, customer group, status; old and new
spellings), new `customer_alias_manual` (empty until a person decides a name).

**Models (schema silver):** `file_version`, `extraction_latest` (lineage);
`customer_source`, `customer_master`, `customer_known_name`, `customer_match_decision`,
`customer_match`; `contract`; `tariff`, `tariff_line`, `ftl_rate`, `part_load_rate`,
`surcharge`, `diesel_index`, `diesel_floater_band`, `toll_rate`, `subcontractor`,
`cost_rate`, `cost_extra`; `shipment`, `shipment_extra`, `shipment_priced`;
`invoice_line`, `invoice_check`; `review_candidate`.

**First results:** every planted file issue is flagged (customer file 5, contracts 3,
price lists 3, shipments 95 rows + 15 duplicates + 80 odd prices, invoices 163 with the
right reason). 26 customer names with two swapped letters ("Schilfrand
Vrepackungstechnik") have a similarity of 0.67-0.77: below 0.85, so they go to review,
and their shipments wait (ERROR CUSTOMER_REVIEW) until a person decides.

**Errors met and fixed:**
- The 2025 cost extras found no version: the cost file writes "Jahr 2024" for the
  version 01.11.2024-31.12.2025. Rule now: the version starting in that year, else the one
  ending in it (decision 65).
- Every toll CO2 class came out as 2: the pattern took the first number of "CO2-Klasse 1".
  Now it takes the last number.
- dbt unit tests cannot mock tables with array columns (dbt writes `cast(null as ARRAY)`):
  the matching logic moved into `customer_match_decision` (no arrays), which is tested.
- A unit test expectation was wrong: "1.633" in a German file is 1633, not 1.633; the
  plausibility check marks it ERROR. That is exactly the "declare the locale, never guess"
  rule.

**Verify:** `.\scripts\dbt.ps1 build` (245 pass, 2 known warnings);
`.\scripts\dbt.ps1 test --select test_type:unit` (2 unit tests).

## Step 7: publish to ref
**Why:** `ref` is what phase 7 trusts. Only OK and WARN rows get there, and every ref
model has an enforced **dbt contract**: its column names and types are written in
`models/ref/_ref.yml`; dbt first creates the empty table with exactly these columns and
then inserts, so a changed column fails the build instead of reaching the pricing engine.

| ref table | Rows | From |
|---|---|---|
| `customer` (SCD2: valid_from, valid_to, is_current) | 40 | snapshot `silver.customer_snapshot` |
| `customer_contact`, `customer_alias` | 36, 137 | snapshot; customer files + matched names |
| `customer_contract` | 40 | `silver.contract` |
| `tariff`, `tariff_line` | 9, 864 | `silver.tariff`, `silver.tariff_line` |
| `ftl_rate`, `part_load_rate` | 30, 10 | rates |
| `surcharge_rule` | 24 | catalogue (Hebebühne = pickup + delivery) |
| `diesel_index`, `diesel_floater_band`, `toll_rate` | 25, 14, 25 | diesel, toll |
| `subcontractor`, `cost_rate`, `cost_extra` | 3, 606, 14 | costs |
| `lane_price_history_detail`, `lane_price_history` | 7,751, 90 | `silver.shipment_priced` |

**New terms:** *snapshot* = dbt compares the customer master with the last run and keeps
old versions (SCD2); *alias* = the ref model files are called `ref_tariff.sql` etc.
(model names must be unique in dbt and silver has a `tariff` too) but the tables are
`ref.tariff`; *contract* = enforced column names and types.

**4711 history row (first build):** `CUSTOMER 4711 | 20 -> 80 | GROUPAGE | KG_2500 |
n 14 | p10 13.90 | median 14.60 | p90 15.40 | window 2025-11-01 to 2026-11-01`.

**Tests (`dbt_project/tests/ref/`):** brackets start at 0 and touch exactly; percentages
0-100; exactly one valid price list per price list and per contract day; valid_to after
valid_from; no overlapping versions of a rate; p10 <= median <= p90, n >= min_shipments
and n equals the used detail rows; every contract's price list exists; plus
relationships (customer numbers, charge codes, tariff ids) and accepted values.

**Errors met and fixed:** a colon inside a YAML description ("Price list: STD") broke the
file (descriptions are now quoted); `percentile_cont(max(...))` nests two aggregates (the
percentiles of the rule are grouped instead); 9 shipments with an unknown postcode have
no lane (the detail table allows an empty area for these excluded rows).

**Verify:** `.\scripts\dbt.ps1 build` -> 412 pass, 2 known warnings.

## Step 8: review queue and pipeline command
**Why:** problems must reach a person (review queue), and the whole chain must run with
one command that records what happened (`ops.run_summary`).

- `scripts/sync_review_queue.py` (as `dbt_runner`): copies `silver.review_candidate` into
  `ops.review_queue`. One item per entity + id + reason (unique key): new problems are
  inserted, problems still found update their open item, **resolved items stay resolved**,
  open pipeline items no longer found are resolved automatically with a note. Twice in a
  row = same queue.
- `scripts/run_pipeline.py`: `load -> extract -> dbt build (seeds, snapshot, models,
  tests) -> review -> reconcile`; `--from-step dbt`, `--only review`; prints a summary,
  writes `ops.run_summary` (dag `data_pipeline`), exit code 1 if a step fails.

```powershell
python scripts\run_pipeline.py                    # everything, about 70 s
python scripts\run_pipeline.py --from-step dbt    # after a change in dbt or a seed
python scripts\run_pipeline.py --only review
```

## Step 9: reconciliation with the ground truth
`scripts/reconcile_ground_truth.py` compares every ref and silver result with
`data/ground_truth` and writes `docs/reports/phase-06-reconciliation.md`.

| Run | What happened |
|---|---|
| 1 | Shipments, planted issues and the 4711 row already met their targets. Missed: reference data 98.6 %, false alarms 5.2 %, price history 52 %. Cause in every case: 26 customer names with two swapped letters (similarity 0.67-0.77) were correctly sent to review, so their 673 shipments had no customer yet. |
| fix | Manual decision, exactly as designed: the 26 names were added to `seeds/customer_alias_manual.csv`, each checked (one clear candidate, next customer far behind) and noted "proposed, to be confirmed by the owner". |
| 2 | Every target met; the sync resolved the 26 review items automatically. |
| 3 | Nothing new: 92 files skipped, 0 extractions, 0 review changes, identical results. |

**Results (run 2 and 3):** reference data 100 % (1,903 rows); shipments 100 % (7,965
exactly right, 35 wrong but flagged = the planted weight x10, zero weight and unknown
postcode rows, 0 silently wrong); planted issues 100 % in every type; false alarms
0.00 %; price history 117 of 117 lane rows identical; invoices 163 of 163 with the right
reason; 4711: n 14, 13.90 / 14.60 / 15.40.

**Alignment (decision 63):** the generator's `lane_history_expected.csv` used an older,
simpler rule (only odd prices excluded, FTL per 100 kg). It now uses the pipeline's rule
(clean shipments only, no per-shipment prices, 3 x MAD outliers, FTL per road km); only
that one ground truth file changed, the 91 source files are byte-identical.

**What could go wrong:** a script run as `python scripts\x.py` cannot import `common`
unless it adds the project folder to `sys.path` (all scripts do that now).

## Step 10: scenario tests
`tests/integration/test_ingestion_scenarios.py` (marker db, 11 tests): each test copies
files into its own temporary data root and runs in a transaction that is rolled back.

| Scenario | Expected and proven |
|---|---|
| corrected shipment file delivered again | loaded as version 2, `is_latest`; version 1 and its rows stay |
| identical file under another name | SKIPPED_DUPLICATE ("same content already loaded as ...") |
| corrupt xlsx next to a good file | xlsx FAILED with "not a readable Excel file", the other loads, exit code 1, no rows from the bad file |
| unknown file in a source folder | UNKNOWN_FILE |
| file open in Excel (simulated) | FAILED with "open in another program or locked" |
| second run | nothing new, same row counts |
| review queue sync twice | no duplicates; a resolved item stays resolved; a problem no longer found is resolved |
| "1.500" in a German file | 1500 |
| "1.2.26" | 2026-02-01 |
| Excel day 45658 | 2025-01-01 |
| "bis 31.12.2025" | valid_to 2026-01-01 |
| ambiguous customer name | review, not matched (dbt unit test) |
| grants | api_user reads every ref table; ingest_writer cannot change or delete bronze |

**Errors met and fixed:** a module loaded with `importlib` must be put into
`sys.modules` before it runs (dataclasses look it up); the review sync's temporary table
now drops itself (two syncs in one transaction); my "change one value" helper changed
nothing in invoice files (it now changes the last digit); `has_table_privilege` with a
table name was evaluated for tables of other schemas (now by table id).

**Verify:** `pytest` -> 225 passed; `ruff check .` clean; `.\scripts\dbt.ps1 build` ->
412 pass, 2 known warnings; `python scripts\run_pipeline.py` -> SUCCESS, every
reconciliation target met.

## Step 11: documentation and handover
New: `docs/pipeline.md` (flow diagram, steps, commands, timings, lineage),
`docs/data_quality.md` (every check and dq reason, review queue work), the report
`docs/reports/phase-06-reconciliation.md`. Updated: `docs/sources/*.md` (how each source
is read), README, runbook, data dictionary, decisions 55-70, open questions, phases.
dbt documentation: `.\scripts\dbt.ps1 docs generate`, `.\scripts\dbt.ps1 docs serve`.

## Traced: the 4711 history row from the files to the percentiles
The 14 shipments of 4711 from PLZ2 20 to 80, groupage, 2001-2500 kg, in the window
2025-11-01 to 2026-10-31 (all `OK`, none excluded). Net base = base freight - discount;
measure = net base / (chargeable kg / 100).

| Shipment | File, line | Date | Name as written | kg | Base | Discount | Net | Per 100 kg |
|---|---|---|---|---|---|---|---|---|
| SN260706826 | shipments_2026-07.csv, 212 | 2026-07-21 | Elbkante Industrietechnik G.m.b.H. | 2300 | 342.50 | 27.40 | 315.10 | 13.70 |
| SN251204594 | shipments_2025-12.csv, 321 | 2025-12-24 | Elbkante Industrietechnik GmbH | 2300 | 340.11 | 20.41 | 319.70 | 13.90 |
| SN260205156 | shipments_2026-02.csv, 173 | 2026-02-17 | Elbkante Industrietechnik GmbH | 2500 | 377.72 | 30.22 | 347.50 | 13.90 |
| SN260205003 | shipments_2026-02.csv, 20 | 2026-02-03 | ELBKANTE INDUSTRIETECHNIK GMBH | 2300 | 352.50 | 28.20 | 324.30 | 14.10 |
| SN260405800 | shipments_2026-04.csv, 137 | 2026-04-15 | Elbkante Industrietechnik GmbH | 2400 | 373.04 | 29.84 | 343.20 | 14.30 |
| SN260706723 | shipments_2026-07.csv, 109 | 2026-07-10 | Elbkante Industrietechnik GmbH | 2400 | 378.26 | 30.26 | 348.00 | 14.50 |
| SN260405923 | shipments_2026-04.csv, 260 | 2026-04-25 | ELBKANTE INDUSTRIETECHNIK GMBH | 2200 | 349.13 | 27.93 | 321.20 | 14.60 |
| SN261007928 | shipments_2026-10.csv, 341 | 2026-10-27 | Elbkante Industrietechnik GmbH | 2100 | 333.26 | 26.66 | 306.60 | 14.60 |
| SN260104744 | shipments_2026-01.csv, 85 | 2026-01-09 | ELBKANTE INDUSTRIETECHNIK GMBH | 2400 | 386.09 | 30.89 | 355.20 | 14.80 |
| SN251204431 | shipments_2025-12.csv, 158 | 2025-12-11 | Elbkante Industrietechnik G.m.b.H. | 2400 | 382.98 | 22.98 | 360.00 | 15.00 |
| SN260606579 | shipments_2026-06.csv, 327 | 2026-06-25 | ELBKANTE INDUSTRIETECHNIK GMBH | 2400 | 396.52 | 31.72 | 364.80 | 15.20 |
| SN260706735 | shipments_2026-07.csv, 121 | 2026-07-11 | ELBKANTE INDUSTRIETECHNIK GMBH | 2300 | 385.00 | 30.80 | 354.20 | 15.40 |
| SN260907391 | shipments_2026-09.csv, 149 | 2026-09-12 | Elbkante Industrietechnik GmbH | 2100 | 351.52 | 28.12 | 323.40 | 15.40 |
| SN260506022 | shipments_2026-05.csv, 40 | 2026-05-05 | Elbkante Industrietechnik G.m.b.H. | 2200 | 373.04 | 29.84 | 343.20 | 15.60 |

The way through the pipeline:
1. **load:** each line becomes a row of `bronze.raw_shipment_history` (text, e.g.
   `Grundfracht = "342,50"`, `Rabatt = "-27,40"`).
2. **silver.shipment:** German numbers -> 342.50 and 27.40 (discount positive), the three
   spellings normalise to "elbkante industrietechnik" -> customer 4711 (`NORMALIZED_NAME`).
3. **silver.shipment_priced:** net 315.10 / 23 = 13.70 per 100 kg; band KG_2500 (2,300 kg);
   list price check: 2026 contract 8 % -> STD 2026, zone 7, 15.80 x 23 = 363.40, charged
   342.50 = -5.75 % (within 8 %, OK). The December 2025 rows use the 2025 contract (6 %)
   and the 2025 list.
4. **ref.lane_price_history_detail:** 14 rows, median 14.60, MAD 0.55, none more than
   3 x 0.55 = 1.65 from the median -> none excluded.
5. **ref.lane_price_history:** sorted values, positions 0-13; p10 at 1.3 = 13.90 + 0.3 x 0
   = **13.90**; median at 6.5 = (14.60 + 14.60) / 2 = **14.60**; p90 at 11.7 = 15.40 +
   0.7 x 0 = **15.40**; n = **14**.

## Traced: one price cell "15,80" to ref.tariff_line
1. **Excel:** `standard_groupage.xlsx`, sheet "Tarif 2026", cell I19. Excel *shows* "15,80"
   (number format `#,##0.00` on a German computer) but *stores* the number 15.8.
2. **load** (`xlsx_cells`): `bronze.raw_excel_cell` row: sheet "Tarif 2026", cell_ref I19,
   row 19, col 9, raw_value "15.8", value_type `n`, number_format `#,##0.00`.
3. **extract** (`tariff`): zone header row 8 ("Zone 1" ... "Zone 8"), bracket column A,
   unit column B ("Einheit"): `bronze.extracted_tariff_line`: zone_text "Zone 7",
   bracket_text "2001-2500", unit_text "EUR/100 kg", price_text "15.8", price_value_type
   `n`, refs `{price: I19, zone: I8, bracket: A19, unit: B19}`; the table row in
   `extracted_tariff` has validity "gültig vom 01.01.2026 bis 31.12.2026" (A5) and the
   minimum "45,00" (footnote A24).
4. **silver.tariff:** `STD-20260101`, owner STANDARD, valid 2026-01-01 to 2027-01-01
   (end day + 1), minimum 45.00. **silver.tariff_line:** zone 7 (from "Zone 7"), (2000,
   2500] (from "2001-2500"), PER_100KG (unit column), price 15.8 (number cell, read as
   stored), dq OK.
5. **ref.tariff_line:** `STD-20260101/7/2000 | zone 7 | 2000 | 2500 | PER_100KG | 15.8000 |
   cell I19`. A price written as text "15,80" (as in customer 2250's list) takes the same
   path but is read with the German locale of the file.

## Commands of phase 6
```powershell
python -m ingestion.cli sources                    # the catalogue
python -m ingestion.cli load --dry-run             # what would be loaded
python -m ingestion.cli load                       # load (one transaction per file)
python -m ingestion.cli extract                    # layout extractors
.\scripts\dbt.ps1 build                            # seeds, snapshot, models, tests
.\scripts\dbt.ps1 test --select test_type:unit     # dbt unit tests
python scripts\sync_review_queue.py                # review queue
python scripts\reconcile_ground_truth.py           # compare with the ground truth
python scripts\run_pipeline.py                     # all of the above
.\scripts\dbt.ps1 docs generate; .\scripts\dbt.ps1 docs serve   # lineage graph
```

## Common errors and fixes
| Error | Fix |
|---|---|
| only 7 of 12 weight brackets found | label pattern allowed 3 digits only; any length now |
| 2025 cost extras without a version | the sheet writes "Jahr 2024" for the version from 2024-11-01; match the start year first |
| every toll CO2 class = 2 | first number of "CO2-Klasse 1" is the 2 of CO2; take the last number |
| dbt unit test: syntax error at `ARRAY` | dbt cannot mock array columns; test a model without arrays |
| "1.633" became 1633 | correct for a German file (thousands dot); the plausibility check makes it ERROR |
| YAML error near a description | a colon in an unquoted value; quote descriptions |
| `aggregate function calls cannot be nested` | percentile fraction from a grouped column, not `max()` |
| ref model name already used | dbt model names are unique: `ref_<name>.sql` with `alias` |
| `No module named 'common'` | scripts add the project folder to `sys.path` |
| shell turned `\r` in a path into a line break | edit such files with the editor, not with inline shell text |
| dbt "Logging error" with arrows | Windows console code page; `scripts\dbt.ps1` sets UTF-8 |
| reconciliation targets missed in run 1 | 26 letter-swap names in review; decided in the manual seed, run again |

## 10 questions to answer about phase 6
1. Name the five steps of the pipeline and what each one writes.
2. Why is bronze never changed, and what happens when a corrected file arrives?
3. What is the difference between `raw_excel_cell` and `extracted_tariff_line`, and why
   are they separate?
4. Why does dbt, not Python, decide that "1.500" is 1500? Where is the locale declared?
5. What do OK, WARN and ERROR mean, which reach ref, and which go to the review queue?
6. Walk through the four customer matching steps for "Schilfrand Vrepackungstechnik GmbH".
   Why is it not matched automatically, and how was it decided?
7. How does "bis 31.12.2026" become valid_to 2027-01-01, and why do we store it like that?
8. Which shipments are used for the price history, and how is an outlier recognised?
   Compute p10, median and p90 of the 4711 lane by hand.
9. What does a dbt contract protect against, and what does the customer snapshot keep?
10. How would you show that the pipeline is correct without the ground truth (with real
    data)? Which checks still work?

## Follow-up after review (2026-10-27)
1. **TYPO matching rule instead of 26 manual rows** (decision 61, migration V017).
   *Damerau-Levenshtein distance* = the number of single-letter edits between two texts:
   a letter inserted, deleted, replaced, or two neighbouring letters swapped
   ("vrepackung" -> "verpackung" = 1; plain Levenshtein would count the swap as 2). New
   function `ref.damerau_levenshtein(a, b)`. Rule (after normalising): distance <= 1 (<= 2
   for names longer than 20 characters) to exactly one customer, every other customer at
   least 2 edits further away -> matched automatically, method TYPO, confidence 0.90
   (dbt vars `typo_*`). All 26 letter-swap names are now TYPO matches (distance 1, the
   next customer 8 or more edits away); `customer_alias_manual.csv` is empty and stays
   for cases no rule decides. Unit test cases: a typo, a typo in a long name, and a name
   one edit from two customers ("Seetal Bau Ots"), which must NOT be TYPO.
2. **Decision 68 checked:** the 80 shipments with `PRICE_DEVIATION` are all `WARN` (no other
   reason) - exactly the 80 planted odd prices. 39 are inside the history window and
   excluded as `DQ_NOT_OK`, 41 are before the window; 0 are used. The 4711 lane: 14 used,
   0 excluded (scope CUSTOMER and ALL). Overall exclusions: ALL 86 DQ_NOT_OK, 172
   OUTLIER_MAD, 125 PER_SHIPMENT_PRICE (3,700 used); CUSTOMER 86 / 125 / 125 (3,747 used).
3. **Report without timestamp:** `docs/reports/phase-06-reconciliation.md` changes only when
   results change (two runs gave the identical file); run times are in `ops.run_summary`.
4. **Open question added:** who works the review queue and in which tool (phase 10 or 12).

## Follow-up 2: the outlier rule (decision 71)
**Question:** 172 (ALL) and 125 (CUSTOMER) rows were excluded as OUTLIER_MAD although the
planted odd prices were already excluded as DQ_NOT_OK. Were they real anomalies?

**Analysis of the excluded rows (first rule: 3 x MAD only):** 0 planted issues, all normal
prices; typically 10-11 % from the lane median (74 of the 172 ALL rows less than 10 %);
mostly from small lanes (86 rows in lanes with n < 5, 61 with 5-9); the MAD of these lanes
was only 1.5-1.8 % of the median, so 3 x MAD was about 5 %, below the normal +/- 6 %
price variation; 137 of 172 ALL rows came from customers with a contract discount and 19
from customers with their own price list (the ALL scope mixes customers paying 0-12 %
less). Not anomalies, so the rule was changed.

**New rule:** outlier only in lanes with n >= 10 (`outlier_min_lane_n`) AND more than
3 x MAD AND more than 15 % (`outlier_min_deviation_pct`) from the median (macro
`outlier_condition`, column `lane_n` in the detail table). The generator's expected
history uses the same rule.

| | Before | After |
|---|---|---|
| OUTLIER_MAD rows (ALL / CUSTOMER) | 172 / 125 | 13 / 4 (all 15-23 % from the median, lanes n >= 10) |
| Shipments used (ALL / CUSTOMER) | 3,700 / 3,747 | 3,859 / 3,868 |
| Published lane rows (ALL / CUSTOMER) | 72 / 45 | 93 / 65 |
| Average p10-p90 width, same lanes, ALL | 2.54 EUR (11.3 % of the median) | 3.05 EUR (13.8 %) |
| Average p10-p90 width, same lanes, CUSTOMER | 2.32 EUR (10.0 %) | 2.96 EUR (13.1 %) |
| 4711 lane | n 14, 13.90 / 14.60 / 15.40 | unchanged |

**Effect on band widths:** the bands get wider because normal prices are no longer cut
away (41 of 72 ALL lanes and 25 of 45 customer lanes keep exactly the same width; the
largest widening is 4.67 EUR). A wider band means fewer quotes are called "outside the
history" by phase 7; it reflects the real spread of prices instead of an artificially
narrow one. 21 more lanes per scope now have enough shipments to be published.
