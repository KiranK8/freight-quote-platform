# Data dictionary

Database `freight` (PostgreSQL 16). Seven schemas: `ops`, `bronze`, `ref`, `app`,
`quote`, `silver`, `gold`.

This document is the design source for the SQL migrations in `sql/migrations/`.
The "Meaning" texts are also stored in the database as `COMMENT ON` so database
tools show them.

## Conventions

| Topic | Rule |
|---|---|
| Money | `numeric(12,2)` (up to 9 999 999 999.99 EUR, exact cents) |
| Rates | `numeric(12,4)` (e.g. EUR per 100 kg, EUR per km) |
| Percentages | `numeric(6,2)`, `CHECK 0..100`; margins `CHECK -100..100` |
| Weights, volumes, loading metres, distances | `numeric(12,3)`; weights, volumes and ldm `> 0`, distances `>= 0` |
| Dimensions | `numeric(8,1)` in cm, `> 0` |
| PLZ | `char(5)`, `CHECK ~ '^[0-9]{5}$'` |
| Country | `char(2)`, ISO 3166 alpha-2, `CHECK ~ '^[A-Z]{2}$'` |
| Times | `timestamptz`, default `now()`; stored in UTC, shown in Europe/Berlin |
| Dates without time | `date` |
| Status / type codes | `text` + `CHECK (col IN (...))`, upper case |
| Free codes from dbt seeds | `text` + `CHECK ~ '^[A-Z][A-Z0-9_]*$'` (validated in application code) |
| SHA-256 hashes | `char(64)`, `CHECK ~ '^[0-9a-f]{64}$'` |
| E-mail | `citext` (case-insensitive text) |
| Surrogate keys | `bigint GENERATED ALWAYS AS IDENTITY`; `uuid` for load ids |
| IDs of dbt-owned rows (customer, contract, tariff, rule) | `text`, no foreign key (see ownership rule) |
| Foreign keys | only between migration-owned tables, always `ON DELETE RESTRICT` |
| Change tracking | `created_at` / `updated_at`; `updated_at` set by trigger on `quote.rfq` and `quote.quote` |
| Validity periods | `valid_from` (first day valid) and optional `valid_to` (first day **no longer** valid); `CHECK (valid_to IS NULL OR valid_to > valid_from)`; key includes `valid_from` |
| Size bands (weight, ldm) | a band covers values **over** `from_value` **up to and including** `to_value`: `(from, to]`, as in "bis 500 kg"; `to_value` empty = no upper limit |
| Rule value status | `value_status` `ASSUMPTION` (default, still to be confirmed) or `CONFIRMED`, plus free-text `source_note` on every business rule table |

## Validity periods and the price-date lookup

Versioned reference data uses **half-open periods** `[valid_from, valid_to)`:
the start day counts, the end day does not. `valid_to` empty means open-ended.
Example: `valid_from 2026-01-01`, `valid_to 2026-07-01` covers January to June; the
next version starts on `2026-07-01` without gap or overlap.

**Lookup rule: "the value valid on the price date".** For a code and a price date
`d`, use the row with

```sql
valid_from <= d AND (valid_to IS NULL OR d < valid_to)
ORDER BY valid_from DESC
LIMIT 1
```

- Tables with only `valid_from` (`ref.company_profile`): a version applies until the
  next version starts. Overlaps cannot occur: the key forbids two versions with the
  same start.
- Tables with `valid_from` and `valid_to` (`ref.conversion_rule`, `ref.margin_policy`,
  `ref.vat_rate`, `ref.service_type_rule`, `ref.history_rule`): periods of the same
  code must not overlap. The loader validates this before writing, and an automated
  test fails if two rows of the same code have overlapping periods.
- **The same convention applies to ALL tables with validity periods**, including the
  dbt-built `ref` tables of phase 6 (`ref.tariff`, `ref.tariff_line`, `ref.ftl_rate`,
  `ref.surcharge_rule`, `ref.cost_rate`, `ref.customer_contract`, and any other table
  with `valid_from` / `valid_to`): start day included, end day excluded.
- **Converting source dates (done in silver):** source files and contracts usually
  state an *inclusive* end date, e.g. "gültig bis 31.12.2026" / "valid until
  31.12.2026" meaning 31 December is still valid. Silver converts it by adding one day:
  `valid_to = 2027-01-01`. Raw end dates stay unchanged in bronze; only silver and
  `ref` use the half-open convention. An open end ("unbefristet", empty) becomes
  `valid_to = NULL`.
- No valid row for a date is an error: the pricing engine stops and the request goes
  to `ops.review_queue`; it never guesses a value.
- The quote stores the date used in `quote.quote.price_date`, so every quote can be
  recalculated later with exactly the same values.

## Table ownership

| Owner | Tables |
|---|---|
| SQL migrations (phases 2-3) | all of `ops`, `bronze`, `app`, `quote`; `ref.company_profile`, `ref.conversion_rule`, `ref.margin_policy`, `ref.vat_rate`, `ref.quote_settings`, `ref.quote_terms`, `ref.distance_cache`, `ref.service_type_rule`, `ref.history_rule`, `ref.history_weight_band`, `ref.zone_band` (phase 4), view `ref.v_rules_current`. The `ref` rule tables are filled from `config/*.yaml` by `scripts/load_business_rules.py` |
| dbt seeds (phases 3-4) | `ref.charge_type`, `ref.charge_alias`, `ref.packaging_type`, `ref.packaging_alias`, `ref.service_level` (phase 3); `ref.depot`, `ref.depot_catchment`, `ref.island_postcode`, `ref.postcode_exception`, `ref.tariff_zone_map` (phase 4; the zone map is generated by `scripts/generate_zone_map.py`) |
| dbt models (phase 4) | `silver.postal_code_place`, `silver.postal_code_located`; `ref.postal_code`, `ref.plz_area_centroid`, `ref.postal_code_source`, `ref.depot_coverage` (moved from phase 6, decision 30); `ref.location_search` and the seeds `ref.city_exonym`, `ref.foreign_place` (phase 11, decision 132) |
| dbt models (phase 6) | the other `silver` tables; `ref.customer`, `ref.customer_contact`, `ref.customer_alias`, `ref.customer_contract`, `ref.tariff`, `ref.tariff_line`, `ref.ftl_rate`, `ref.surcharge_rule`, `ref.diesel_index`, `ref.diesel_floater_band`, `ref.toll_rate`, `ref.cost_rate`, `ref.lane_price_history`, `ref.lane_price_history_detail` |

`ref.service_type_rule` and `ref.history_rule` were planned as dbt models (phase 6) and
moved to migration ownership in phase 3: they are parameters set by people, not data
derived from sources (decision 22).
| dbt models (phase 12) | all of `gold` |

Migration-owned tables never have foreign keys into dbt-owned tables, because dbt
drops and rebuilds its tables. Such ids are stored as plain values and validated in
application code.

---

## Schema `ops`: operations and housekeeping

Run logs, load audit, the migration history and items that need a human decision.

### ops.schema_migration
- **Owner:** SQL migrations (created by the migration runner itself) · **Phase:** 2
- **Grain:** one migration file that has been applied to this database
- **Primary key:** `version`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| version | integer | no | | `> 0` | Migration number from the file name (V007 = 7) |
| name | text | no | | | Descriptive part of the file name, e.g. `quote_tables` |
| checksum | char(64) | no | | SHA-256 hex | SHA-256 of the file content; detects edits after applying |
| applied_at | timestamptz | no | `now()` | | When the migration was applied |
| applied_by | text | no | `current_user` | | Database user that applied it |
| duration_ms | integer | no | | `>= 0` | How long the migration took, in milliseconds |

### ops.load_log
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 6)
- **Grain:** one attempt to load one source file into bronze, or one load of the configuration files into `ref` (`source_type` `CONFIG`, from phase 3)
- **Primary key:** `load_id`
- **Extra rule:** a bronze file hash can have at most one `SUCCESS` row (partial unique index), so the same file is never loaded twice. Configuration loads (`CONFIG`) are excluded since V010: they synchronise `ref` with the YAML files and may legitimately be repeated
- **Logical file identity (V014, phase 6):** `logical_key` = source + period or key (e.g. `shipments:2025-05`). New content for an existing logical file is loaded as the next `file_version`; `(logical_key, file_version)` is unique for `SUCCESS` rows. Silver uses only the latest version (`ops.v_file_version.is_latest`)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| load_id | uuid | no | `gen_random_uuid()` | | Unique id of this load attempt; copied to every bronze row it writes |
| file_name | text | no | | | Name of the source file |
| file_hash | char(64) | no | | SHA-256 hex | SHA-256 of the file content; identifies the same file under any name |
| source_type | text | no | | `CUSTOMER`, `CONTRACT`, `TARIFF`, `RATE`, `SURCHARGE`, `DIESEL_INDEX`, `DIESEL_FLOATER`, `TOLL_RATE`, `COST_RATE`, `SHIPMENT_HISTORY`, `INVOICE`, `POSTAL_CODE`, `CONFIG`, `UNKNOWN` (V014) | Kind of source (`CONFIG` = business rule YAML files, V009; `UNKNOWN` = file matching no source) |
| rows_loaded | integer | yes | | `>= 0` | Number of rows written; empty while the load is running |
| status | text | no | `'STARTED'` | `STARTED`, `SUCCESS`, `FAILED`, `SKIPPED_DUPLICATE`, `UNKNOWN_FILE` (V014) | Result of the load |
| message | text | yes | | | Error text or remark |
| load_ts | timestamptz | no | `now()` | | When the load started |
| source_name | text | yes | | source in `config/sources.yaml` | Source, e.g. `shipments_new`; empty for `CONFIG` loads (V014) |
| logical_key | text | yes | | | Logical file identity, e.g. `shipments:2025-05`, `contract:4711_2026` (V014) |
| file_version | integer | yes | | `>= 1`; unique per `logical_key` for `SUCCESS` | Version of the logical file (V014) |
| file_size | bigint | yes | | `>= 0` | File size in bytes (V014) |
| number_locale | text | yes | | `de`, `iso` | How numbers are written in the file, from `config/sources.yaml` (V014) |
| reader | text | yes | | | Reader used: `csv`, `fixed_width`, `xlsx_cells`, `docx_text`, `pdf_text_tables`, `geonames_zip` (V014) |
| finished_ts | timestamptz | yes | | | When the load ended (V014) |

### View ops.v_file_version
- **Owner:** SQL migrations · **Phase:** 6 (V014)
- **Grain:** one successfully loaded file version
- Columns: `load_id`, `source_name`, `source_type`, `logical_key`, `file_version`, `file_name`, `file_hash`, `file_size`, `number_locale`, `reader`, `load_ts`, **`is_latest`** (the version silver uses). Readable by `role_ingest` and `role_transform`.

### ops.extraction_log
- **Owner:** SQL migrations · **Phase:** 6 (V014)
- **Grain:** one run of one layout extractor (`ingestion/extractors`) on one loaded file
- **Primary key:** `extraction_id`
- **Extra rule:** one `SUCCESS` per `(load_id, extractor, extractor_version)`: an extractor version runs once per file; a new version extracts again and silver uses the newest successful run

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| extraction_id | uuid | no | `gen_random_uuid()` | | Unique id of the run; copied to every extracted row |
| load_id | uuid | no | | FK `ops.load_log` | Loaded file the extractor read |
| extractor | text | no | | | Extractor name, e.g. `tariff`, `contract` |
| extractor_version | text | no | | | Version of the extractor code |
| status | text | no | `'STARTED'` | `STARTED`, `SUCCESS`, `FAILED` | Result |
| rows_extracted | integer | yes | | `>= 0` | Extracted rows |
| message | text | yes | | | Error text or remark |
| extracted_at | timestamptz | no | `now()` | | When the extraction ran |

### ops.review_queue
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 6 by `scripts/sync_review_queue.py`)
- **Grain:** one item that needs a human decision
- **Primary key:** `item_id`; **unique:** `(entity, entity_id, reason_code)` (V014): a repeated sync updates the item instead of adding a duplicate; resolved items stay resolved

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| item_id | bigint identity | no | generated | | Running number of the review item |
| entity | text | no | | `RFQ`, `QUOTE`, `TARIFF`, `CUSTOMER`, `SHIPMENT`, `OTHER`, `CONTRACT`, `INVOICE`, `SURCHARGE`, `RATE`, `COST`, `FILE` (V014) | Kind of record that needs review |
| entity_id | text | no | | | Id of that record (e.g. rfq id or quote id) |
| reason_code | text | no | | upper-case code | Why it needs review, e.g. `ABOVE_AUTO_LIMIT`, `UNKNOWN_PLZ` |
| detail | jsonb | no | `'{}'` | | Additional facts for the reviewer |
| created_at | timestamptz | no | `now()` | | When the item was created |
| assigned_to | text | yes | | | User id of the person handling it |
| resolved_at | timestamptz | yes | | set together with `resolution` | When it was resolved; empty = open |
| resolution | text | yes | | set together with `resolved_at` | What was decided |
| last_seen_at | timestamptz | yes | | | Last pipeline run that still found the problem (V014) |

### ops.email_outbox
- **Owner:** SQL migrations (V021) · **Phase:** 9 (written by the quote API; sent from phase 12)
- **Grain:** one e-mail to send, written in the same transaction as the change it reports (transactional outbox, decision 97)
- **Primary key:** `id`; partial index on `created_at` of PENDING rows

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| id | bigint identity | no | generated | | Running number |
| template | text | no | | `REQUEST_RECEIVED`, `QUOTE_READY`, `QUOTE_REJECTED`, `QUOTE_ACCEPTED_SALES`; since V029 also `ANALYST_REMINDER`, `MORNING_SUMMARY`, `JOB_FAILURE`, `PRICE_ALERT` | Which e-mail |
| recipient_type | text | no | | `USER`, `GUEST_REQUEST`, `SALES`; since V029 also `ANALYST`, `ADMIN` | Kind of recipient |
| recipient_ref | text | no | | | `user_id`, request id or `SALES` - never an e-mail address |
| quote_no | text | yes | | `Q-YYYY-NNNNNN` | Quote the e-mail is about |
| payload | jsonb | no | `'{}'` | no personal data | Values for the template (versions, amounts, customer message) |
| status | text | no | `'PENDING'` | `PENDING`, `SENT`, `FAILED` | Sending state |
| created_at | timestamptz | no | `now()` | | When the order was written |
| sent_at | timestamptz | yes | | set exactly when SENT | When it was sent |
| attempts | integer | no | `0` | `>= 0` | Sending attempts |
| last_error | text | yes | | | Error of the last failed attempt (e-mail addresses removed) |
| next_attempt_at | timestamptz | no | `now()` | | Earliest time of the next attempt: retries wait 1, 2, 4, 8 minutes; FAILED after 5 attempts (V029); index `ix_email_outbox_due` |

Rights: `role_api` SELECT, INSERT, UPDATE of `status, sent_at, attempts, last_error,
next_attempt_at` (the mailer, V029); `role_transform` SELECT (gold, V029).

### Function ops.resolve_quote_review (V022)
`ops.resolve_quote_review(p_quote text, p_resolution text, p_user text) returns integer`:
resolves the open review items with entity `QUOTE` and entity id `Q-YYYY-NNNNNN/<version>`
(SECURITY DEFINER, search_path fixed); only `role_api` may execute it. Called by the quote
API on approve, reject and reprice.

### ops.watermark
- **Owner:** SQL migrations · **Phase:** 2 (used from phase 6)
- **Grain:** one incremental data source
- **Primary key:** `source`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| source | text | no | | | Name of the incremental source, e.g. `rfq_request` |
| last_value | text | no | | | Last processed position (timestamp or id as text) |
| updated_at | timestamptz | no | `now()` | | When the watermark was last moved |

### ops.run_summary
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 6 by `scripts/run_pipeline.py`, dag `data_pipeline`; Airflow from phase 12)
- **Grain:** one run of one scheduled workflow (Airflow DAG) or pipeline run
- **Primary key:** `(dag, run_id)`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| run_id | text | no | | | Run id given by the scheduler (unique per DAG) |
| dag | text | no | | | Name of the workflow |
| started | timestamptz | no | `now()` | | Start time |
| finished | timestamptz | yes | | `>= started` | End time; empty while running |
| files | integer | no | `0` | `>= 0` | Files processed |
| rfqs | integer | no | `0` | `>= 0` | Freight requests processed |
| quotes | integer | no | `0` | `>= 0` | Quotes created |
| failures | integer | no | `0` | `>= 0` | Failed items |
| status | text | no | `'RUNNING'` | `RUNNING`, `SUCCESS`, `PARTIAL`, `FAILED` | Overall result |

---

## Schema `bronze`: raw data exactly as received

Append-only: rows are inserted, never updated or deleted. All source values are `text`
so that nothing is lost or rejected on the way in; interpretation happens in silver.
Two levels (phase 6, decisions 55-56):

1. **Faithful raw** (`raw_*`): what the file contains, without interpreting the layout:
   rows of CSV and fixed-width files, every non-empty Excel cell, every Word paragraph,
   PDF text line and table cell.
2. **Extracted** (`extracted_*`): values located by the Python layout extractors
   (`ingestion/extractors`), still text, each with lineage (file, sheet, cell or block)
   and an extraction confidence.

| Table | Level | Grain | Fed by |
|---|---|---|---|
| `raw_customer` | 1 | one row of a customer file | `customers/customers_erp.csv`, `customers/customers_legacy.txt` |
| `raw_shipment_history` | 1 | one row of a shipment file | `shipments/shipments_*.txt` (old layout), `shipments_*.csv` |
| `raw_invoice` | 1 | one invoice line | `invoices/invoices_*.csv` |
| `raw_diesel_index` | 1 | one month | `diesel/diesel_index_monthly.csv` |
| `raw_diesel_floater_band` | 1 | one band | `diesel/diesel_floater_bands.csv` |
| `raw_excel_cell` | 1 | one non-empty cell | `tariffs/*.xlsx`, `rates/*.xlsx`, `surcharges/*.xlsx`, `costs/*.xlsx` |
| `raw_document_block` | 1 | one paragraph, PDF line or table cell | `contracts/*.docx`, `contracts/*.pdf`, `toll/*.pdf` |
| `raw_postal_code` | 1 | one GeoNames row | `data/raw/geonames/<date>/DE.zip` |
| `raw_rfq_request` | 1 | one web request | quote API (phase 9) |
| `extracted_tariff`, `extracted_tariff_line` | 2 | one price table / one price | tariff extractor |
| `extracted_ftl_rate`, `extracted_part_load_rate` | 2 | one rate | rates extractor |
| `extracted_surcharge` | 2 | one catalogue row | surcharge extractor |
| `extracted_subcontractor`, `extracted_cost_rate`, `extracted_ftl_cost`, `extracted_cost_extra` | 2 | one subcontractor / cost / FTL cost / extra | cost extractor |
| `extracted_toll_rate` | 2 | one toll rate | toll extractor |
| `extracted_contract_term` | 2 | one contract term with evidence | contract extractor |

Replaced in V015 (never filled): `raw_contract_text`, `raw_tariff_excel`, `raw_ftl_rate`,
`raw_surcharge`, `raw_toll_rate`.

### Metadata columns (in every level 1 table)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| load_id | uuid | no | | FK `ops.load_log` (except `raw_rfq_request`) | Load attempt that wrote this row |
| load_ts | timestamptz | no | `now()` | | When the row was written |
| source_file | text | no | | | Source file name |
| file_hash | char(64) | no | | SHA-256 hex | SHA-256 of the source file |
| row_number | integer | no | | `>= 1` | Position of the row (cell, block) in the source file |
| raw_payload | jsonb | no | | | The complete original row (cell, block) as JSON, with the original column names |

- **Primary key (all level 1 tables):** `(load_id, row_number)`
- **Owner:** SQL migrations · **Phase:** 2, reworked in phase 6 (V015) · **Privileges:** `role_ingest` select and insert, `role_transform` select

### Lineage columns (in every level 2 table)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| extraction_id | uuid | no | | FK `ops.extraction_log` | Extractor run that wrote the row |
| item_no | integer | no | | `>= 1` | Position within the run |
| load_id | uuid | no | | FK `ops.load_log` | Loaded file the values come from |
| source_file | text | no | | | Source file name |
| sheet | text | yes | | | Worksheet (Excel) or page (PDF) of the main value |
| source_ref | text | no | | | Cell address or block of the main value, e.g. `J18`, `block 14` |
| refs | jsonb | no | `'{}'` | | Where each value was found: field -> cell or block |
| confidence | numeric(3,2) | no | | `0`-`1` | How certain the extractor is |

- **Primary key (all level 2 tables):** `(extraction_id, item_no)`
- **Owner:** SQL migrations (V016) · **Phase:** 6

### bronze.raw_customer
Customer master data exports: new ERP (CSV) and old system (fixed width, columns mapped
by `config/layouts/customers_legacy.yaml`).

| Column | Type | Null | Meaning |
|---|---|---|---|
| customer_no | text | yes | Customer number in the source system |
| name | text | yes | Company name |
| street | text | yes | Street and house number |
| plz | text | yes | Postcode as delivered |
| city | text | yes | City |
| contact | text | yes | Contact person |
| email | text | yes | Contact e-mail |
| phone | text | yes | Contact phone |
| payment_terms | text | yes | Payment terms as text (`30 Tage netto`, old: `30`) |
| customer_group | text | yes | Customer group as delivered (`INDUSTRY`, old `IND`) (V015) |
| credit_limit | text | yes | Credit limit as delivered (V015) |
| status | text | yes | Status as delivered (`aktiv`, old `A`) (V015) |

### bronze.raw_shipment_history
Past shipments with the amounts charged; old fixed-width layout
(`config/layouts/shipments_old.yaml`) and new CSV layout map to the same columns.

| Column | Type | Null | Meaning |
|---|---|---|---|
| shipment_no | text | yes | Shipment number |
| ship_date | text | yes | Shipping date (`02.03.2026`, old `20241202`, sometimes an Excel day number) |
| customer | text | yes | Customer name as typed (one of its spellings) |
| from_plz | text | yes | Pickup postcode |
| to_plz | text | yes | Delivery postcode |
| service | text | yes | Service as delivered (`Stückgut`, old `STG`) |
| kg | text | yes | Real weight in kg |
| ldm | text | yes | Loading metres |
| pallets | text | yes | Number of pallets |
| base_freight | text | yes | Base freight amount |
| diesel | text | yes | Diesel surcharge amount |
| toll | text | yes | Toll amount |
| extras | text | yes | Other surcharges as free text (`Avis 15,00; HB 25,00; PT 4x4,50`) |
| net_total | text | yes | Net invoice total |
| cost | text | yes | Subcontractor cost |
| service_level | text | yes | Service level (`Standard`, old `STD`) (V015) |
| packaging | text | yes | Packaging (`Europalette`, old `EP`) (V015) |
| volume | text | yes | Volume in m3 (V015) |
| chargeable_kg | text | yes | Chargeable weight (V015) |
| zone | text | yes | Tariff zone (V015) |
| discount | text | yes | Discount amount (negative in the new layout) (V015) |
| insurance | text | yes | Insurance amount (V015) |

### bronze.raw_invoice
Invoice lines, one per shipment (V015). Columns: `invoice_no`, `invoice_date`,
`customer_no`, `shipment_no`, `net`, `vat`, `gross` (all text, nullable).

### bronze.raw_diesel_index
Published diesel price index, one row per month.

| Column | Type | Null | Meaning |
|---|---|---|---|
| period | text | yes | Period, e.g. `2026-09` |
| price | text | yes | Price as delivered (`1,620`) |
| unit | text | yes | Unit, e.g. `EUR/l` |
| source_url | text | yes | Where the value was published (column `Quelle`) |

### bronze.raw_diesel_floater_band
Diesel floater table (V015). Columns: `price_from` (included), `price_to` (excluded),
`surcharge_pct` (all text, nullable).

### bronze.raw_excel_cell
Every non-empty cell of every Excel file (V015).

| Column | Type | Null | Rule | Meaning |
|---|---|---|---|---|
| sheet | text | no | | Worksheet name |
| cell_ref | text | no | | Cell address, e.g. `J18` |
| row_idx | integer | no | `>= 1` | Row number |
| col_idx | integer | no | `>= 1` | Column number (1 = A) |
| raw_value | text | no | | Value as stored (numbers with a dot, e.g. `15.8`; text as typed, e.g. `15,02`) |
| value_type | text | no | `n`, `s`, `d`, `b`, `f` | number, text, date, true/false, formula |
| number_format | text | yes | | Excel number format, e.g. `#,##0.00` |
| merged_range | text | yes | | Merged range the cell starts, e.g. `A4:J4` |

### bronze.raw_document_block
Every paragraph (Word), text line (PDF) and table cell (V015).

| Column | Type | Null | Rule | Meaning |
|---|---|---|---|---|
| page | integer | no | `>= 1` | Page (PDF); 1 for Word |
| block_no | integer | no | `>= 1` | Position of the paragraph, line or table in the document |
| block_type | text | no | `HEADING`, `PARAGRAPH`, `LINE`, `TABLE_CELL` | Kind of block |
| style | text | yes | | Word style, e.g. `Heading 2` |
| text | text | no | | Text exactly as extracted |
| table_no | integer | yes | set exactly for `TABLE_CELL` | Table number |
| table_row | integer | yes | set exactly for `TABLE_CELL` | Row in the table |
| table_col | integer | yes | set exactly for `TABLE_CELL` | Column in the table |

### Level 2 value columns (all text unless noted)
| Table | Columns |
|---|---|
| `extracted_tariff` | `table_no` (integer), `orientation` (`ZONES_IN_COLUMNS`/`ZONES_IN_ROWS`), `document_title_text`, `table_title_text`, `validity_text`, `sheet_validity_text`, `minimum_text`, `footnote_text` |
| `extracted_tariff_line` | `table_no` (integer), `zone_text`, `bracket_text`, `unit_text`, `price_text`, `price_value_type` |
| `extracted_ftl_rate` | `validity_text`, `vehicle_text`, `km_band_text`, `price_text`, `min_price_text` |
| `extracted_part_load_rate` | `validity_text`, `km_band_text`, `price_text` |
| `extracted_surcharge` | `validity_text`, `name_text`, `value_text`, `unit_text`, `basis_text`, `condition_text`, `minimum_text` |
| `extracted_subcontractor` | `sub_id_text`, `name_text`, `areas_text` |
| `extracted_cost_rate` | `sub_id_text`, `validity_text`, `zone_text`, `bracket_text`, `unit_text`, `cost_text` |
| `extracted_ftl_cost` | `valid_from_text`, `valid_to_text`, `vehicle_text`, `km_band_text`, `cost_text` |
| `extracted_cost_extra` | `year_text`, `name_text`, `value_text`, `unit_text` |
| `extracted_toll_rate` | `title_text`, `validity_text`, `weight_class_text`, `axles_text`, `emission_class_text`, `co2_class_text`, `ct_per_km_text` |
| `extracted_contract_term` | `term` (`CONTRACT_ID`, `CUSTOMER`, `VALIDITY`, `PRICE_BASIS`, `DISCOUNT`, `DIESEL`, `TOLL`, `PAYMENT_TERMS`), `value_text`, `value2_text`, `detail_text`, `evidence_text` (the matching sentence), `pattern_id`, `block_no` (integer) |

### bronze.raw_postal_code
German postcodes from the GeoNames postal code dump (tab-separated, 12 columns).

| Column | Type | Null | Meaning |
|---|---|---|---|
| country_code | text | yes | ISO country code |
| postal_code | text | yes | Postcode |
| place_name | text | yes | Place name |
| admin_name1 | text | yes | State (Bundesland) name |
| admin_code1 | text | yes | State code |
| admin_name2 | text | yes | District (Regierungsbezirk) name |
| admin_code2 | text | yes | District code |
| admin_name3 | text | yes | County (Kreis) name |
| admin_code3 | text | yes | County code |
| latitude | text | yes | Latitude (WGS84) |
| longitude | text | yes | Longitude (WGS84) |
| accuracy | text | yes | Accuracy of the coordinates (1 = estimated, 6 = centroid) |

### bronze.raw_rfq_request
Every freight request exactly as the website sent it to the API (phase 9). It is not
a file load, so `load_id` has no foreign key: the API creates one id per request,
`source_file` is `'web_api'`, `file_hash` is the SHA-256 of `body`, `row_number` is 1.
- **Extra rule:** `request_id` is unique, so a request sent twice is stored once.

| Column | Type | Null | Meaning |
|---|---|---|---|
| request_id | text | no | Id the website gives each submission (unique) |
| received_at | text | yes | Time the API received it |
| user_id | text | yes | Logged-in user id, empty for guests |
| is_guest | text | yes | `true` if submitted without login |
| client_ip_hash | text | yes | Hash of the client IP address (no plain IP stored) |
| user_agent | text | yes | Browser identification |
| body | jsonb | no | The complete request as JSON |

---

## Schema `ref`: reference data and business rules

### ref.build_info
- **Owner:** SQL migrations (V021) · **Phase:** 9 · **Grain:** exactly one row (`singleton = true`)
- Written by the pipeline after a successful `dbt build` (as `dbt_runner`) and by the business rule loader after a load with changes; the quote API empties its snapshot cache when `build_id` changes (decision 99).

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| singleton | boolean | no | `true` | `CHECK (singleton)`, primary key | Makes the table hold one row |
| build_id | text | no | | | Id of the last reference build (`<run_id>-<time>` or `rules-<time>`; `initial` after V021) |
| built_at | timestamptz | no | `now()` | | When it was written |
| run_id | text | yes | | | Pipeline run (`ops.run_summary.run_id`) |

### ref.company_profile
- **Owner:** SQL migrations (filled by Python from `config/company.yaml`) · **Phase:** 2 (filled in phase 3)
- **Grain:** one version of the company master data, valid from a date until the next version starts
- **Primary key:** `company_id`; `valid_from` unique

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| company_id | bigint identity | no | generated | | Running number of the version |
| name | text | no | | | Legal company name |
| street | text | no | | | Street and house number |
| plz | char(5) | no | | PLZ | Postcode |
| city | text | no | | | City |
| country | char(2) | no | `'DE'` | ISO code | Country |
| phone | text | yes | | | Phone number |
| email | citext | yes | | contains `@` | General e-mail address |
| website | text | yes | | | Website address |
| vat_id | text | yes | | `^DE[0-9]{9}$` | VAT identification number (USt-IdNr.) |
| register_court | text | yes | | | Register court (Registergericht) |
| register_no | text | yes | | | Commercial register number (HRB) |
| managing_director | text | yes | | | Managing director(s) (Geschäftsführer) |
| iban | text | yes | | IBAN format | Bank account IBAN |
| bic | text | yes | | BIC format | Bank BIC |
| bank_name | text | yes | | | Bank name |
| logo_path | text | yes | | | Path of the logo used on documents |
| valid_from | date | no | `current_date` | unique | First day this version applies |

### ref.conversion_rule
- **Owner:** SQL migrations (filled by Python) · **Phase:** 2 (filled in phase 3)
- **Grain:** one version of one conversion factor, valid for a period
- **Primary key:** `(rule_code, valid_from)`
- **Extra rule:** periods of the same `rule_code` must not overlap (automated test)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| rule_code | text | no | | upper-case code | Code, e.g. `CBM_TO_KG`, `LDM_TO_KG`, `TRUCK_LDM`; phase 7 adds `BREAK_WEIGHT_ENABLED`, `VEHICLE_7_5T_MAX_KG`/`_LDM`, `VEHICLE_12T_MAX_KG`/`_LDM`, `TOLL_KM_SHARE`, `TOLL_CO2_CLASS`, `REVIEW_ZONE_EDGE_KM`, `PART_LOAD_COST_FACTOR`, `MAX_LENGTH_CM`, `MAX_WIDTH_CM`, `MAX_HEIGHT_CM`, `MAX_UNIT_WEIGHT_KG`; phase 8 adds `PICKUP_LEAD_WORKING_DAYS`, `PICKUP_MAX_DAYS_AHEAD` |
| value | numeric(12,4) | no | | `>= 0` (V018; was `> 0`) | Factor value; 0/1 for switches such as `BREAK_WEIGHT_ENABLED` |
| unit | text | no | | | Unit of the factor, e.g. `kg/m3` |
| description | text | no | | | What the factor is used for |
| valid_from | date | no | `current_date` | | First day the factor applies |
| valid_to | date | yes | | `IS NULL OR > valid_from` | First day the factor no longer applies; empty = open-ended |
| value_status | text | no | `'ASSUMPTION'` | `ASSUMPTION`, `CONFIRMED` | Whether the value is confirmed (V009) |
| source_note | text | yes | | | Where the value comes from or who confirmed it (V009) |

### ref.margin_policy
- **Owner:** SQL migrations (filled by Python) · **Phase:** 2 (filled in phase 3)
- **Grain:** one version of the margin policy of one service type, valid for the period `[valid_from, valid_to)`
- **Primary key:** `(service_type, valid_from)`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| service_type | text | no | | `GROUPAGE`, `PART_LOAD`, `FTL` | Service type the policy applies to |
| min_margin_pct | numeric(6,2) | no | | `-100..100` | Lowest margin allowed without approval |
| max_auto_quote_eur | numeric(12,2) | no | | `> 0` | Net amount above which a quote needs approval |
| approval_role | text | no | `'ANALYST'` | `ANALYST`, `ADMIN` | Role that may approve exceptions |
| valid_from | date | no | `current_date` | | First day the policy applies |
| valid_to | date | yes | | `IS NULL OR > valid_from` | First day the policy no longer applies; empty = open-ended (V009) |
| value_status | text | no | `'ASSUMPTION'` | `ASSUMPTION`, `CONFIRMED` | Whether the value is confirmed (V009) |
| source_note | text | yes | | | Where the value comes from or who confirmed it (V009) |

### ref.vat_rate
- **Owner:** SQL migrations (filled by Python) · **Phase:** 2 (filled in phase 3)
- **Grain:** one VAT rate of one country, valid for the period `[valid_from, valid_to)`
- **Primary key:** `(country, valid_from)`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| country | char(2) | no | | ISO code | Country |
| valid_from | date | no | | | First day the rate applies |
| rate | numeric(6,2) | no | | `0..100` | VAT rate in percent |
| valid_to | date | yes | | `IS NULL OR > valid_from` | First day the rate no longer applies; empty = open-ended (V009) |
| value_status | text | no | `'ASSUMPTION'` | `ASSUMPTION`, `CONFIRMED` | Whether the value is confirmed (V009) |
| source_note | text | yes | | | Where the value comes from or who confirmed it (V009) |

### ref.quote_settings
- **Owner:** SQL migrations (filled by Python) · **Phase:** 2 (filled in phase 3)
- **Grain:** one named setting
- **Primary key:** `key`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| key | text | no | | `^[a-z][a-z0-9_]*$` | Setting name, e.g. `validity_days` |
| value | text | no | | | Setting value as text |
| description | text | no | | | What the setting controls |
| value_status | text | no | `'ASSUMPTION'` | `ASSUMPTION`, `CONFIRMED` | Whether the value is confirmed (V009) |
| source_note | text | yes | | | Where the value comes from or who confirmed it (V009) |

### ref.quote_terms
- **Owner:** SQL migrations (filled by Python) · **Phase:** 2 (filled in phase 3)
- **Grain:** one numbered term in one language
- **Primary key:** `(term_no, language)`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| term_no | smallint | no | | `> 0` | Order of the term on the quote |
| language | char(2) | no | | `de`, `en` | Language |
| text | text | no | | | Term text printed on quotes |

### ref.distance_cache
- **Owner:** SQL migrations (filled by `pricing_engine/geo.py` as `api_user`) · **Phase:** 2 (filled from phase 4)
- **Grain:** one distance between two postcodes, in this direction
- **Primary key:** `(from_plz, to_plz)`
- **Use (decision 38):** `straight_km` depends only on the coordinates; road km for a quote is recalculated from it with the `DETOUR_FACTOR` valid on the price date. `road_km` is informational. Each row remembers the postcode load it was computed from (`postcode_load_id`, V013); a row from an older load than `ref.postal_code_source` is recomputed and overwritten automatically.

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| from_plz | char(5) | no | | PLZ | Start postcode |
| to_plz | char(5) | no | | PLZ | Destination postcode |
| road_km | numeric(12,3) | no | | `>= 0` | **Informational, computed at the time** the row was stored (straight km x detour factor valid then; routed km for `OSRM`). Never used for pricing (V012) |
| toll_km_share | numeric(6,2) | yes | | `0..100` | Share of the distance on toll roads, in percent |
| method | text | no | | `HAVERSINE`, `OSRM` | How it was calculated (straight line with factor, or road routing) |
| computed_at | timestamptz | no | `now()` | | When it was calculated |
| straight_km | numeric(12,3) | yes | | `>= 0` | Straight-line km between the postcode centroids (haversine); independent of business rules (V011) |
| postcode_load_id | uuid | yes | | FK `ops.load_log` | GeoNames load whose coordinates were used; a row from an older load is recomputed and overwritten (V013) |

### ref.service_type_rule
- **Owner:** SQL migrations (filled from `config/business_rules.yaml`) · **Phase:** 3 (V009)
- **Grain:** one version of the limits of one service type
- **Primary key:** `(service_type, valid_from)`
- **Use:** the engine tests service types by `priority` (1 first) and takes the first whose limits the shipment fits (chargeable kg and ldm)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| service_type | text | no | | `GROUPAGE`, `PART_LOAD`, `FTL` | GROUPAGE, PART_LOAD or FTL |
| max_chargeable_kg | numeric(12,3) | no | | `> 0` | Highest chargeable weight (kg) this service type accepts |
| max_ldm | numeric(12,3) | no | | `> 0` | Highest number of loading metres this service type accepts |
| priority | smallint | no | | `> 0` | Order of testing: 1 is tried first |
| valid_from | date | no | | | First day the limits apply |
| valid_to | date | yes | | `IS NULL OR > valid_from` | First day the limits no longer apply; empty = open-ended |
| value_status | text | no | `'ASSUMPTION'` | `ASSUMPTION`, `CONFIRMED` | ASSUMPTION (still to be confirmed) or CONFIRMED |
| source_note | text | yes | | | Where the value comes from or who confirmed it |

### ref.history_rule
- **Owner:** SQL migrations (filled from `config/business_rules.yaml`) · **Phase:** 3 (V009)
- **Grain:** one version of the rules for comparing a new price with past shipments; one version valid at a time
- **Primary key:** `rule_id`; `valid_from` unique
- **Extra rule:** `0 < low_percentile < high_percentile < 100`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| rule_id | text | no | | upper-case code | Id of this rule version, e.g. `HIST_2026` |
| lookback_months | smallint | no | | `1..60` | How many months of past shipments are compared |
| min_shipments | integer | no | | `>= 1` | Fewest comparable shipments needed; below this the check is `NO_HISTORY` |
| low_percentile | numeric(5,2) | no | | see extra rule | Lower percentile of the normal range, e.g. 10 (p10) |
| high_percentile | numeric(5,2) | no | | see extra rule | Upper percentile of the normal range, e.g. 90 (p90) |
| compare_measure | text | no | | `NET_BASE_PER_100KG`, `NET_BASE_PER_LDM`, `NET_BASE_PER_KM` | Price measure compared |
| valid_from | date | no | | unique | First day the rule applies |
| valid_to | date | yes | | `IS NULL OR > valid_from` | First day the rule no longer applies; empty = open-ended |
| value_status | text | no | `'ASSUMPTION'` | `ASSUMPTION`, `CONFIRMED` | ASSUMPTION (still to be confirmed) or CONFIRMED |
| source_note | text | yes | | | Where the value comes from or who confirmed it |

### ref.history_weight_band
- **Owner:** SQL migrations (filled from `config/business_rules.yaml`) · **Phase:** 3 (V009)
- **Grain:** one size band of one service type within one history rule version
- **Primary key:** `(rule_id, service_type, band_code)`; FK `rule_id` to `ref.history_rule`
- **Band meaning:** `(from_value, to_value]`: over `from_value`, up to and including `to_value`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| rule_id | text | no | | FK `ref.history_rule` | History rule version the band belongs to |
| service_type | text | no | | `GROUPAGE`, `PART_LOAD`, `FTL` | GROUPAGE, PART_LOAD or FTL |
| band_code | text | no | | upper-case code | Band name, e.g. `KG_0500` or `LDM_06_08` |
| measure | text | no | | `KG`, `LDM` | KG (chargeable weight) or LDM (loading metres) |
| from_value | numeric(12,3) | no | | `>= 0` | Lower limit, not included (band starts above it) |
| to_value | numeric(12,3) | yes | | `IS NULL OR > from_value` | Upper limit, included; empty = no upper limit |

### ref.zone_band
- **Owner:** SQL migrations (filled from `config/business_rules.yaml`) · **Phase:** 4 (V011)
- **Grain:** one version of one zone of one tariff
- **Primary key:** `(tariff_id, zone, valid_from)`
- **Band meaning:** `(km_from, km_to]`: over `km_from`, up to and including `km_to`; road km are whole numbers, so zone 1 = 0-100 km, zone 2 = 101-200 km
- **Use:** zone of a shipment when neither end is in the depot catchment, and the basis of the zone map

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| tariff_id | text | no | | upper-case code | Tariff the zones belong to, e.g. `STANDARD` |
| zone | smallint | no | | `> 0` | Zone number, 1 = shortest distances |
| km_from | integer | no | | `>= 0` | Lower limit in road km, not included |
| km_to | integer | yes | | `IS NULL OR > km_from` | Upper limit in road km, included; empty = no upper limit |
| valid_from | date | no | | | First day the band applies |
| valid_to | date | yes | | `IS NULL OR > valid_from` | First day the band no longer applies; empty = open-ended |
| value_status | text | no | `'ASSUMPTION'` | `ASSUMPTION`, `CONFIRMED` | ASSUMPTION (still to be confirmed) or CONFIRMED |
| source_note | text | yes | | | Where the value comes from or who confirmed it |

### Function ref.damerau_levenshtein(a text, b text) -> integer
- **Owner:** SQL migrations (V017) · **Phase:** 6 (review)
- Number of single-letter edits (insert, delete, replace, swap of two neighbouring letters)
  between two texts ("optimal string alignment"); used by `silver.customer_match_decision`
  for the TYPO rule. Executable by `role_transform` and `role_api`.

### View ref.v_rules_current
- **Owner:** SQL migrations · **Phase:** 3 (V009)
- **Grain:** one rule value valid today (Europe/Berlin), one row per `rule_table` + `rule_code`
- **Content:** `conversion_rule` (by code), `service_type_rule` (`<TYPE>.MAX_CHARGEABLE_KG`, `.MAX_LDM`, `.PRIORITY`), `margin_policy` (`<TYPE>.MIN_MARGIN_PCT`, `.MAX_AUTO_QUOTE_EUR`, `.APPROVAL_ROLE`), `vat_rate` (by country), `history_rule` (`RULE_ID`, `LOOKBACK_MONTHS`, ...), `quote_settings` (by key, no validity), `zone_band` (`<TARIFF>.ZONE_<n>`, value `km_from-km_to`, since V011)
- **Columns:** `rule_table`, `rule_code`, `value` (text), `unit`, `valid_from`, `valid_to`, `value_status`, `source_note`

### dbt seeds in ref (phase 3)
- **Owner:** dbt seeds (`dbt_project/seeds/*.csv`, types and tests in `seeds/_seeds.yml`) · **Phase:** 3
- **Tables are owned by** `role_transform`; `role_api` reads them (V002 default privileges)

| Table | Grain | Key | Columns |
|---|---|---|---|
| ref.charge_type | one kind of charge on a quote | `charge_code` | `charge_code` text, `name_de` text, `name_en` text, `category` text (`FREIGHT`, `DISCOUNT`, `SURCHARGE`, `ACCESSORIAL`, `INSURANCE`), `vat_applicable` boolean, `sort_order` integer (unique), `is_active` boolean |
| ref.charge_alias | one spelling of a charge | `raw_name`; `normalized_name` unique | `raw_name` text, `normalized_name` text (= lower(trim(raw_name))), `charge_code` text (-> charge_type), `language` text (`de`, `en`) |
| ref.packaging_type | one kind of packaging | `code` | `code` text, `name_de` text, `name_en` text, `length_cm` numeric(8,1), `width_cm` numeric(8,1), `max_height_cm` numeric(8,1), `tare_kg` numeric(12,3) (empty = no fixed size), `default_stackable` boolean, `counts_as_pallet` boolean |
| ref.packaging_alias | one spelling of a packaging | `raw_name`; `normalized_name` unique | `raw_name` text, `normalized_name` text, `packaging_code` text (-> packaging_type) |
| ref.service_level | one delivery speed or appointment | `code` | `code` text, `name_de` text, `name_en` text, `transit_days` smallint, `charge_code` text (-> charge_type; empty = no extra charge) |
| ref.vehicle_toll_class (phase 7) | one truck size | `vehicle` | `vehicle` text (`7.5t`, `12t`, `40t` as in `ref.ftl_rate`), `toll_weight_class` text, `toll_axles` text, `toll_emission_class` text (exactly as in `ref.toll_rate`), `value_status` text, `note` text. Used for the full-truck toll without contract (decision 73) |

### dbt seeds in ref (phase 4: geography)
- **Owner:** dbt seeds · **Phase:** 4 · tables owned by `role_transform`, read by `role_api`

| Table | Grain | Key | Columns |
|---|---|---|---|
| ref.depot | one depot | `depot_id` | `depot_id` text, `name` text, `plz` text (-> postal_code; coordinates come from there, never stored here) |
| ref.depot_catchment | one postcode area served directly by a depot | `plz2` | `depot_id` text (-> depot), `plz2` text (2 digits) |
| ref.island_postcode | one postcode on an island | `plz` | `plz` text (-> postal_code), `island` text, `sea` text (`NORTH`, `BALTIC`), `connection` text (`FERRY`, `BRIDGE`, `DAM`), `surcharge_applies` boolean (= connection is FERRY), `value_status` text, `note` text |
| ref.postcode_exception | one postcode with special handling | `plz` | `plz` text (-> postal_code), `handling` text (`REVIEW_ALWAYS`: never an automatic quote), `reason` text (e.g. `OUT_OF_SCOPE_AUTO_QUOTE`), `value_status` text, `note` text (decision 40) |
| ref.tariff_zone_map | one postcode area (or range) of one tariff | `(tariff_id, plz2_from)` | `tariff_id` text (`STANDARD`), `plz2_from` text, `plz2_to` text (included), `zone` smallint (1-8), `km_from_depot` integer (information), `main_city` text (information) |

### dbt models in ref (phase 4: geography)
- **Owner:** dbt models · **Phase:** 4 · source: GeoNames (CC BY 4.0) via `bronze.raw_postal_code`

| Table | Grain | Key | Columns |
|---|---|---|---|
| ref.location_search | one postcode and one located place (decision 132) | `plz`, `place` | `plz` text; `place` text (located GeoNames place, never an organisation name); `city` text (main place of the postcode); `state` text; `lat` / `lon` numeric(9,6) (postcode centroid); `name_ae` / `name_a` text (place normalised: lower case, umlauts as ae/oe/ue or a/o/u, ß as ss, "-" and "/" as spaces, no brackets; macro `normalize_place`; pg_trgm GIN and text_pattern_ops indexes); `is_main_place` boolean; `city_postcodes` int (postcodes of the place in the state); `city_rank` int (1 = nearest the centre of those postcodes) |
| ref.city_exonym | one English name of a German city | `exonym` | `exonym` text (Munich), `city` text (München, as in location_search.place), `state` text, `value_status`, `note` |
| ref.foreign_place | one well-known place outside Germany | `name` | `name` text (Wien, Vienna), `country` text (ISO), `value_status`, `note`; must never equal a German place name (dbt test) |
| ref.postal_code | one German postcode | `plz` | `plz` char(5); `primary_city` text (from located places: name that starts the most other names, else first listed; without located places: the area's main city); `all_places` text[] (located place names only; empty without located places); `state` text (empty for 87491); `county` text; `lat` / `lon` numeric(9,6) (centroid of the located places, else the area centre); `location_accuracy` text (`EXACT`, `PLZ3_CENTROID`, `PLZ2_CENTROID`); `plz2`, `plz3` text; `is_island`, `island_surcharge` boolean; `review_required` boolean, `review_reason` text (from `ref.postcode_exception`); `accuracy` smallint (lowest GeoNames accuracy of the located places); `has_located_place` boolean; `place_count` bigint (located places) |
| ref.plz_area_centroid | one PLZ3 or PLZ2 area | `(level, area)` | `level` text (`PLZ3`, `PLZ2`), `area` text, `lat` / `lon` numeric(9,6) (average of the centroids of `silver.postal_code_located`), `postcode_count` bigint, `main_city` text |
| ref.postal_code_source | the postcode load in use (one row) | `load_id` | `load_id` uuid (ops.load_log), `loaded_at` timestamptz, `source_file` text, `source_rows` bigint; compared with `ref.distance_cache.postcode_load_id` (decision 38) |
| ref.depot_coverage | one postcode area served by a depot | `plz2` | `plz2` text, `depot_id` text, `depot_name` text, `depot_plz` text |

### dbt-owned ref tables (phase 6: published reference data)

Seeds (phase 3, extended in phase 6): `ref.charge_type`, `ref.charge_alias` (+ old-system
codes HB, HB Abholung, PT, FTG, FZT, EXP, Fixtag, Insel, Gefahrgutzuschlag (ADR),
Versicherungsprämie), `ref.packaging_type`, `ref.packaging_alias` (+ HP, IP, GB, KT),
`ref.service_level`, new `ref.code_alias` (domain, raw_name, normalized_name, code) and
`ref.customer_alias_manual` (raw_name, customer_no, decided_by, decided_at, note).

Models: built by `dbt build` from silver; **only rows with dq_status OK or WARN**; every
model has an enforced dbt contract (column names and types below). The model files are
called `ref_<name>.sql` (dbt model names must be unique; silver has models with the same
names), the tables are `ref.<name>`. Readable by `role_api` (V002 default privileges).

#### ref.customer
Customer master with history (SCD2 from customer_snapshot); is_current = today's data. Phase 6.

- **Grain:** one customer and version (SCD2) · **Key:** `(customer_no, valid_from)` · **Owner:** dbt model `ref_customer` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| customer_no | text | Customer number |
| name | text | Company name (from the ERP export, else the old system) |
| legal_form | text | Legal form (GmbH, GmbH & Co. KG, AG, KG, e.K.) |
| street | text | Street and house number |
| plz | text | Postcode (5 digits) |
| city | text | City |
| customer_group | text | RETAIL, INDUSTRY, AUTOMOTIVE, FOOD, RETAIL_PARTNERS |
| payment_terms_days | integer | Payment terms in days |
| credit_limit | numeric(12,2) | Credit limit in EUR |
| status | text | ACTIVE, INACTIVE, BLOCKED |
| in_erp_file | boolean | Customer is in the new ERP export |
| in_legacy_file | boolean | Customer is in the old system export |
| valid_from | timestamp with time zone | Start of this version (snapshot) |
| valid_to | timestamp with time zone | End of this version; empty = current |
| is_current | boolean | This is the current version |
| source_file | text | File the data comes from |

#### ref.customer_contact
Contact person of each current customer.

- **Grain:** one current customer with a contact person · **Key:** `customer_no` · **Owner:** dbt model `ref_customer_contact` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| customer_no | text | Customer number |
| contact_name | text | Contact person |
| email | text | E-mail (always an .example domain in the synthetic data) |
| phone | text | Phone |

#### ref.customer_alias
Every resolvable spelling of a customer name (customer files, automatic and manual matches).

- **Grain:** one spelling of a customer name · **Key:** `alias` · **Owner:** dbt model `ref_customer_alias` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| alias | text | Name as written in a file |
| normalized_name | text | Normalised form used for matching |
| customer_no | text | Customer the name means |
| match_method | text | MASTER_FILE, MANUAL, CUSTOMER_NO, NORMALIZED_NAME, TYPO, FUZZY |
| match_confidence | numeric(4,3) | Confidence of the match (1 = certain) |

#### ref.customer_contract
Customer contracts (OK and WARN) with price list, discount, diesel and toll terms and evidence.

- **Grain:** one contract document · **Key:** `contract_id` · **Owner:** dbt model `ref_customer_contract` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| contract_id | text | Contract number, e.g. RV-2026-4711 |
| customer_no | text | Customer |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| price_basis | text | STANDARD, CUSTOMER or GROUP |
| tariff_ref | text | Price list: STD, KT-<no> or GRP-<group> |
| discount_pct | numeric(6,2) | Discount on the base freight in percent |
| diesel_mode | text | FLOATER or FIXED |
| diesel_fixed_pct | numeric(6,2) | Fixed diesel percent (diesel_mode FIXED) |
| toll_mode | text | PERCENT, INCLUDED or PER_KM |
| toll_value | numeric(10,4) | Toll percent of the net freight or EUR per road km |
| payment_terms_days | integer | Payment terms in days |
| min_confidence | numeric(3,2) | Lowest extraction confidence of the terms |
| evidence | jsonb | Matching sentence per term |
| dq_status | text | OK or WARN |
| dq_reasons | text[] | Warnings, e.g. VALIDITY_YEAR_ONLY |
| source_file | text | Contract document |

#### ref.tariff
Price list versions (OK and WARN).

- **Grain:** one price list version · **Key:** `tariff_id` · **Owner:** dbt model `ref_tariff` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| tariff_id | text | Price list version, e.g. STD-20260101 |
| tariff_ref | text | Price list: STD, KT-<no>, GRP-<group> |
| owner | text | STANDARD, CUSTOMER or GROUP |
| owner_ref | text | Customer number or group; empty for the standard list |
| name | text | Title of the price list |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| minimum_charge | numeric(12,2) | Minimum freight per shipment |
| dq_status | text | OK or WARN |
| dq_reasons | text[] | Warnings, e.g. VALIDITY_OVERLAP_ADJUSTED |
| source_file | text | Price list file |
| sheet | text | Worksheet |

#### ref.tariff_line
Prices per price list version, zone and weight bracket (kg_from, kg_to].

- **Grain:** one price: version, zone, weight bracket · **Key:** `tariff_line_id` · **Owner:** dbt model `ref_tariff_line` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| tariff_line_id | text | tariff_id/zone/kg_from |
| tariff_id | text | Price list version |
| zone | smallint | Tariff zone 1-8 |
| kg_from | integer | Bracket: over this weight |
| kg_to | integer | Bracket: up to and including this weight |
| unit | text | PER_SHIPMENT or PER_100KG |
| price | numeric(12,4) | Price in EUR; empty when on_request |
| on_request | boolean | No price: on request (quote goes to review) |
| dq_status | text | OK or WARN |
| source_file | text | Price list file |
| sheet | text | Worksheet |
| cell_ref | text | Cell of the price |

#### ref.ftl_rate
Full truck load rates per vehicle and distance band.

- **Grain:** one FTL rate: version, vehicle, distance band · **Key:** `(valid_from, vehicle, km_from)` · **Owner:** dbt model `ref_ftl_rate` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| vehicle | text | Vehicle (7.5t, 12t, 40t) |
| km_from | integer | Band: over this road km |
| km_to | integer | Band: up to and including this road km; empty = open |
| price_per_km | numeric(10,4) | EUR per road km |
| min_price | numeric(12,2) | Minimum price |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| source_file | text | Rates file |
| sheet | text | Worksheet |
| cell_ref | text | Cell |

#### ref.part_load_rate
Part load rates per distance band (EUR per loading metre).

- **Grain:** one part load rate: version, distance band · **Key:** `(valid_from, km_from)` · **Owner:** dbt model `ref_part_load_rate` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| km_from | integer | Band: over this road km |
| km_to | integer | Band: up to and including; empty = open |
| price_per_ldm | numeric(10,4) | EUR per loading metre |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| source_file | text | Rates file |
| sheet | text | Worksheet |
| cell_ref | text | Cell |

#### ref.surcharge_rule
Surcharge rules: charge code, calculation method, value, min, max, trigger, validity.

- **Grain:** one surcharge rule version · **Key:** `surcharge_id` · **Owner:** dbt model `ref_surcharge_rule` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| surcharge_id | text | charge_code-valid_from |
| charge_code | text | Charge (ref.charge_type) |
| calc_method | text | PERCENT_OF_BASE, PER_SHIPMENT, PER_UNIT, PER_KM, PER_100KG, PERCENT_OF_GOODS_VALUE, PER_HOUR |
| value | numeric(12,4) | Amount in EUR or percentage |
| min_amount | numeric(12,2) | Minimum amount |
| max_amount | numeric(12,2) | Maximum amount |
| trigger | jsonb | When and how it applies (basis, unit, stop, per, free_minutes, condition) |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| name_de | text | Name in the catalogue |
| source_file | text | Catalogue file |
| sheet | text | Worksheet |
| cell_ref | text | Cell of the name |

#### ref.diesel_index
Monthly diesel price.

- **Grain:** one month · **Key:** `month` · **Owner:** dbt model `ref_diesel_index` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| month | date | First day of the month |
| price_eur_per_l | numeric(6,3) | Diesel price in EUR per litre |
| source_note | text | Where the price comes from |
| source_file | text | Index file |

#### ref.diesel_floater_band
Diesel floater: price band [price_from, price_to) -> surcharge percent.

- **Grain:** one diesel price band · **Key:** `price_from` · **Owner:** dbt model `ref_diesel_floater_band` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| price_from | numeric(6,3) | Diesel price from (included) |
| price_to | numeric(6,3) | Diesel price to (excluded) |
| surcharge_pct | numeric(6,2) | Surcharge in percent of the net freight |
| source_file | text | Floater file |

#### ref.toll_rate
Toll rates in cent per km.

- **Grain:** one toll rate: weight class, axles, CO2 class · **Key:** `(weight_class, axles, co2_class)` · **Owner:** dbt model `ref_toll_rate` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| weight_class | text | Weight class |
| axles | text | Axles |
| emission_class | text | Emission class |
| co2_class | smallint | CO2 class 1-5 |
| ct_per_km | numeric(8,2) | Cent per km |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| source_file | text | Toll table file |

#### ref.subcontractor
Subcontractors and the delivery areas they serve.

- **Grain:** one subcontractor · **Key:** `sub_id` · **Owner:** dbt model `ref_subcontractor` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| sub_id | text | Subcontractor id |
| name | text | Name |
| areas | text[] | First digits of the delivery postcodes served |
| source_file | text | Cost file |

#### ref.cost_rate
Purchase prices: groupage per subcontractor, zone and bracket; FTL per km.

- **Grain:** one purchase price (groupage cell or FTL band) and version · **Key:** `(service_type, sub_id or vehicle, zone, kg_from or km_from, valid_from)` · **Owner:** dbt model `ref_cost_rate` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| service_type | text | GROUPAGE or FTL |
| sub_id | text | Subcontractor (GROUPAGE) |
| zone | smallint | Zone (GROUPAGE) |
| kg_from | integer | Bracket from (GROUPAGE) |
| kg_to | integer | Bracket to (GROUPAGE) |
| vehicle | text | Vehicle (FTL) |
| km_from | integer | Band from (FTL) |
| km_to | integer | Band to (FTL) |
| unit | text | PER_SHIPMENT, PER_100KG or PER_KM |
| cost | numeric(12,4) | Cost in EUR |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| source_file | text | Cost file |
| sheet | text | Worksheet |
| cell_ref | text | Cell |

#### ref.cost_extra
Extra costs of the subcontractors per charge code and version.

- **Grain:** one extra cost per charge code and version · **Key:** `(charge_code, valid_from)` · **Owner:** dbt model `ref_cost_extra` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| charge_code | text | Charge |
| calc_method | text | PER_SHIPMENT, PER_UNIT, PER_100KG or PERCENT_OF_GOODS_VALUE |
| value | numeric(12,4) | Amount or percentage |
| valid_from | date | First valid day |
| valid_to | date | First day no longer valid |
| name_de | text | Name in the cost file |
| source_file | text | Cost file |

#### ref.lane_price_history_detail
Every shipment of the history window per lane group, with the value used and the exclusion reason.

- **Grain:** one shipment of the window in one lane group (scope CUSTOMER or ALL) · **Key:** `(scope, customer_no, shipment_no)` · **Owner:** dbt model `ref_lane_price_history_detail` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| scope | text | CUSTOMER or ALL |
| customer_no | text | Customer (scope CUSTOMER); empty for ALL |
| from_plz2 | text | Pickup postcode area |
| to_plz2 | text | Delivery postcode area |
| service_type | text | GROUPAGE, PART_LOAD or FTL |
| band_code | text | History band (ref.history_weight_band) |
| shipment_no | text | Shipment |
| ship_date | date | Ship date |
| measure | text | NET_BASE_PER_100KG or NET_BASE_PER_KM |
| measure_value | numeric(12,4) | Value of the measure |
| list_measure_value | numeric(12,4) | Standard-list equivalent of the measure: net base / (1 - discount share) x standard list price / price of the list used, same zone and bracket on the ship date (decision 90); empty when either list has no price |
| lane_median | numeric(12,4) | Median of the group (used rows) |
| lane_mad | numeric(12,4) | Median absolute deviation of the group |
| lane_n | integer | Usable shipments of the group before outlier exclusion (outliers only from outlier_min_lane_n) |
| is_excluded | boolean | Not used for the percentiles |
| exclude_reason | text | DQ_NOT_OK, PER_SHIPMENT_PRICE, NO_BAND, OUTLIER_MAD |
| history_rule_id | text | History rule used |
| history_as_of | date | History calculated as of this day |
| window_from | date | First day of the window |
| window_to | date | First day after the window |
| source_file | text | Shipment file |
| source_row | integer | Row in the shipment file |

#### ref.lane_price_history
Price history per lane group: n, p10, median, p90 (percentile_cont) of the measure.

- **Grain:** one lane group with at least min_shipments used shipments · **Key:** `(scope, customer_no, from_plz2, to_plz2, service_type, band_code)` · **Owner:** dbt model `ref_lane_price_history` · **Phase:** 6

| Column | Type | Meaning |
|---|---|---|
| scope | text | CUSTOMER or ALL |
| customer_no | text | Customer (scope CUSTOMER); empty for ALL |
| from_plz2 | text | Pickup postcode area |
| to_plz2 | text | Delivery postcode area |
| service_type | text | GROUPAGE, PART_LOAD or FTL |
| band_code | text | History band |
| measure | text | NET_BASE_PER_100KG or NET_BASE_PER_KM |
| n | integer | Shipments used |
| p10 | numeric(12,2) | 10th percentile |
| median | numeric(12,2) | Median |
| p90 | numeric(12,2) | 90th percentile |
| list_p10 | numeric(12,2) | 10th percentile of the standard-list equivalent measure; compared in scope ALL (decision 90) |
| list_median | numeric(12,2) | Median of the standard-list equivalent measure; base of the history fallback price |
| list_p90 | numeric(12,2) | 90th percentile of the standard-list equivalent measure |
| min_value | numeric(12,4) | Smallest value used |
| max_value | numeric(12,4) | Largest value used |
| min_shipments | integer | Minimum shipments of the history rule |
| history_rule_id | text | History rule used |
| history_as_of | date | History calculated as of this day |
| window_from | date | First day of the window |
| window_to | date | First day after the window |

---

## Schema `app`: website users and their data

### app.web_user
- **Owner:** SQL migrations · **Phase:** 2 (development accounts by `scripts/seed_dev_users.py`; from phase 11 created at the first Keycloak login as PENDING and activated by an administrator, decision 118)
- **Grain:** one person who has logged in to the website
- **Primary key:** `user_id`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| user_id | text | no | | | User id from the login system (Keycloak subject) |
| email | citext | no | | unique, contains `@` | Login e-mail, case-insensitive |
| name | text | yes | | | Display name |
| customer_id | text | yes | | | Linked customer; empty = guest or prospect |
| role | text | no | `'CUSTOMER'` | `CUSTOMER`, `ANALYST`, `ADMIN` | Access level |
| status | text | no | `'PENDING'` | `ACTIVE`, `PENDING`, `BLOCKED` | Account state |
| created_at | timestamptz | no | `now()` | | First login |
| last_login_at | timestamptz | yes | | | Most recent login |
| subject | text | yes | | unique (V026) | Keycloak subject (token claim `sub`), set at the first login; accounts from before phase 11 are linked by their verified e-mail |
| suggested_customer_id | text | yes | | (V026) | Customer found by the e-mail domain (`app.customer_domain`) at the first login; an administrator confirms it |

### app.customer_domain
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 11: new logins of a domain are suggested for its customer; development: `maschinenbau-4711.example` -> 4711)
- **Grain:** one e-mail domain linked to one customer
- **Primary key:** `email_domain`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| email_domain | citext | no | | domain format, e.g. `example.com` | Users with this e-mail domain belong to the customer |
| customer_id | text | no | | | Customer the domain belongs to |
| approved_by | text | yes | | FK `app.web_user`; set together with `approved_at` | Who approved the link |
| approved_at | timestamptz | yes | | set together with `approved_by` | When it was approved |

### app.saved_address
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 10)
- **Grain:** one address saved by one user
- **Primary key:** `address_id`; unique `(user_id, label)`; at most one `PICKUP` and one `DELIVERY` default per user

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| address_id | bigint identity | no | generated | | Running number |
| user_id | text | no | | FK `app.web_user` | Owner of the address |
| label | text | no | | | Name the user gives the address, e.g. "Main warehouse" |
| company | text | yes | | | Company at the address |
| street | text | no | | | Street and house number |
| plz | char(5) | no | | PLZ | Postcode |
| city | text | no | | | City |
| default_for | text | no | `'NONE'` | `PICKUP`, `DELIVERY`, `NONE` | Pre-filled as pickup or delivery address |

---

## Schema `quote`: freight requests and quotes

### quote.rfq
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 7 by `pricing_engine/store.py`)
- **Grain:** one freight request (RFQ) submitted on the website
- **Primary key:** `rfq_id`; `request_id` unique
- **Extra rules:** a logged-in user, a guest e-mail or a customer number must be present (V019), and postcodes and pickup date, except for `REJECTED_INPUT` (V020); `delivery_date >= pickup_date`; ADR requires UN numbers; insurance requires a goods value; German postcodes have 5 digits
- **Filled by:** `pricing_engine/store.py` (phase 7, command line `python -m pricing_engine.cli price <file> --save`), later by the quote API (phase 9). Requests with input errors are saved with status `REJECTED_INPUT` and `input_errors`, without lines and quotes (decision 82)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| rfq_id | bigint identity | no | generated | | Running number of the request |
| request_id | text | no | | unique | Submission id; same as in `bronze.raw_rfq_request` |
| channel | text | no | `'WEB'` | `WEB` | Where the request came from |
| submitted_at | timestamptz | no | `now()` | | When it was submitted |
| user_id | text | yes | | FK `app.web_user` | Logged-in user; empty for guests |
| customer_id | text | yes | | | Customer, if known |
| guest_company | text | yes | | | Company name entered by a guest |
| guest_email | citext | yes | | contains `@` | Guest e-mail |
| guest_phone | text | yes | | | Guest phone |
| customer_reference | text | yes | | | Customer's own reference |
| pickup_company | text | yes | | | Pickup company |
| pickup_street | text | yes | | | Pickup street |
| pickup_plz | text | yes (only `REJECTED_INPUT`, V020) | | 5 digits if country DE (V019; was char(5)) | Pickup postcode |
| pickup_city | text | yes | | | Pickup city |
| pickup_date | date | yes (only `REJECTED_INPUT`, V020) | | | Requested pickup date |
| pickup_window | text | yes | | `HH:MM-HH:MM` | Pickup time window (contract `pickup.time_window`, phase 8) |
| delivery_company | text | yes | | | Delivery company |
| delivery_street | text | yes | | | Delivery street |
| delivery_plz | text | yes (only `REJECTED_INPUT`, V020) | | 5 digits if country DE (V019) | Delivery postcode |
| delivery_city | text | yes | | | Delivery city |
| delivery_date | date | yes | | `>= pickup_date` | Requested delivery date: contract `fixed_date`, else `delivery.date`, else `delivery.deadline` (phase 8) |
| service_level | text | no | | code from `ref.service_level` | Requested service level |
| incoterm | text | yes | | Incoterms 2020 code | Delivery terms (EXW, FCA, DAP, DDP, ...) |
| goods_value_eur | numeric(12,2) | yes | | `>= 0` | Value of the goods |
| insurance_requested | boolean | no | `false` | needs `goods_value_eur` | Transport insurance wanted |
| adr | boolean | no | `false` | needs UN numbers | Dangerous goods |
| adr_un_numbers | text[] | yes | | each 4 digits | UN numbers of the dangerous goods |
| temperature_controlled | boolean | no | `false` | | Temperature-controlled transport |
| tail_lift_pickup | boolean | no | `false` | | Tail-lift needed at pickup |
| tail_lift_delivery | boolean | no | `false` | | Tail-lift needed at delivery |
| avis | boolean | no | `false` | | Delivery notice (Avis) wanted |
| pallet_exchange | boolean | no | `false` | | Pallet exchange wanted |
| notes | text | yes | | | Free text from the customer |
| status | text | no | `'SUBMITTED'` | `SUBMITTED`, `PRICED`, `NEEDS_APPROVAL`, `REJECTED_INPUT` | Processing state |
| created_at | timestamptz | no | `now()` | | Row created |
| updated_at | timestamptz | no | `now()` | trigger | Row last changed |
| requested_service_levels | text[] | no | `{STANDARD}` | codes | Service levels asked for; STANDARD is always priced too (V019) |
| previous_rfq_id | bigint | yes | | FK `quote.rfq` | Request this changed request replaces; its quotes get a new version (V019) |
| dedicated_truck | boolean | no | `false` | | A whole truck was requested, priced as FTL (V019) |
| body_hash | char(64) | yes | | SHA-256 hex | Hash of the request body; the same `request_id` with another body is refused (V019) |
| pickup_country | char(2) | no | `'DE'` | ISO 3166 | Country of the pickup address; not DE -> OUT_OF_SCOPE (V019) |
| delivery_country | char(2) | no | `'DE'` | ISO 3166 | Country of the delivery address (V019) |
| input_errors | jsonb | no | `'[]'` | not empty exactly when `REJECTED_INPUT` | Input errors of a rejected request (V020): engine `{code, message, step, field}` or contract `{field, code, message_de, message_en, message}` (phase 8) |
| response | jsonb | yes | | set together with `response_status` | The answer sent (QuoteResponse or ErrorResponse); returned again for a replay of the same request id and body (V023, decision 96) |
| response_status | smallint | yes | | 200-599 | HTTP status of that answer (201 or 422) (V023) |
| analyst_view | jsonb | yes | | | AnalystQuoteView calculated at submission (cost, margin, history, reasons, trace summary); analysts only, `GET /api/v1/analyst/requests/{request_id}` (V025) |
| guest_token | text | yes | | unique, 32-100 characters (V028) | Private guest link of the whole request (`/guest/<token>`, decision 123); the older per-option links (`quote.quote.public_token`) lead here |
| language | text | no | `'de'` | `de`, `en` | Language of the requester (website language at submission); e-mails to a guest use it (V029) |
| anonymised_at | timestamptz | yes | | | When the guest contact data was removed by the retention job (`guest_data_retention`, V029); event ANONYMISED |

### quote.rfq_line
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 7 by `pricing_engine/store.py`)
- **Grain:** one goods line (e.g. "3 Euro pallets, 450 kg each") of one request
- **Primary key:** `(rfq_id, line_no)`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| rfq_id | bigint | no | | FK `quote.rfq` | Request the line belongs to |
| line_no | smallint | no | | `> 0` | Line number within the request |
| quantity | integer | no | | `> 0` | Number of packages |
| packaging_code | text | no | | code from `ref.packaging_type` | Packaging type |
| description | text | yes | | | Goods description |
| length_cm | numeric(8,1) | yes | | `> 0` | Length per package |
| width_cm | numeric(8,1) | yes | | `> 0` | Width per package |
| height_cm | numeric(8,1) | yes | | `> 0` | Height per package |
| weight_per_unit_kg | numeric(12,3) | yes | | `> 0` | Weight per package |
| total_weight_kg | numeric(12,3) | no | | `> 0` | Total weight of the line |
| stackable | boolean | no | `false` | | Packages can be stacked |
| adr_class | text | yes | | e.g. `3`, `2.1` | ADR hazard class |

### quote.quote
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 7 by `pricing_engine/store.py`)
- **Grain:** one version of one quote
- **Primary key:** `(quote_id, version)`; `public_token` unique
- **Extra rules:** `gross = net + vat`; `chargeable_weight >= actual_weight`; `valid_until >= issue_date` (V019; was `>= price_date`); history percentiles in order; `APPROVED` needs `approved_at`, `ACCEPTED` needs `accepted_at`
- **State machine (V021, decision 95):** trigger `quote_status_change` (function `quote.check_status_change()`) allows only DRAFT -> SHOWN / PENDING_APPROVAL / WITHDRAWN; SHOWN -> ACCEPTED / DECLINED / EXPIRED / WITHDRAWN; PENDING_APPROVAL -> APPROVED / WITHDRAWN / EXPIRED; APPROVED -> ACCEPTED / DECLINED / EXPIRED / WITHDRAWN; any other change raises a check violation
- **Guest token lookup (V024):** index `ix_quote_token_selector` on `left(public_token, 8)`; the API compares the full token in constant time
- **Quote number:** `quote.next_quote_id()` returns `Q-<year>-<6 digits>` from sequence `quote.quote_no_seq`. The number keeps counting across years (no yearly restart); gaps are possible and accepted (see decision 20)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| quote_id | text | no | | `^Q-[0-9]{4}-[0-9]{6}$` | Quote number, e.g. `Q-2026-000123` |
| version | smallint | no | `1` | `> 0` | Version; a changed quote gets a new version |
| rfq_id | bigint | no | | FK `quote.rfq` | Request this quote answers |
| customer_id | text | yes | | | Customer |
| contract_id | text | yes | | | Customer contract used |
| tariff_id | text | yes | | | Tariff used |
| service_type | text | no | | `GROUPAGE`, `PART_LOAD`, `FTL` | Service type chosen by the engine |
| service_level | text | no | | code from `ref.service_level` | Service level |
| price_date | date | no | `current_date` | | Date whose prices were used: the pickup date (phase 7) |
| issue_date | date | no | `current_date` | | Day the quote was issued (V019) |
| valid_until | date | no | | `>= issue_date` | Last day the quote can be accepted: issue date + `validity_days`, not after the pickup date |
| actual_weight_kg | numeric(12,3) | no | | `> 0` | Real total weight |
| volume_m3 | numeric(12,3) | yes | | `> 0` | Total volume |
| ldm | numeric(12,3) | yes | | `> 0` | Loading metres |
| chargeable_weight_kg | numeric(12,3) | no | | `> 0`, `>= actual_weight_kg` | Weight that is priced |
| distance_km | numeric(12,3) | no | | `>= 0` | Road distance |
| zone | text | yes | | | Tariff zone or zone pair |
| net_amount_eur | numeric(12,2) | no | | `>= 0` | Net price after discount |
| discount_eur | numeric(12,2) | no | `0` | `>= 0` | Discount already deducted from the net price |
| vat_eur | numeric(12,2) | no | | `>= 0` | VAT amount |
| gross_amount_eur | numeric(12,2) | no | | `= net + vat` | Price including VAT |
| cost_estimate_eur | numeric(12,2) | yes | | `>= 0` | Estimated internal cost |
| margin_pct | numeric(6,2) | yes | | `-100..100` | Margin in percent of the net price |
| base_per_100kg | numeric(12,4) | yes | | `>= 0` | Base freight per 100 kg chargeable weight |
| hist_n | integer | no | `0` | `>= 0` | Number of comparable past shipments |
| hist_p10 | numeric(12,2) | yes | | `<= hist_median` | 10th percentile of past prices |
| hist_median | numeric(12,2) | yes | | `<= hist_p90` | Median of past prices |
| hist_p90 | numeric(12,2) | yes | | | 90th percentile of past prices |
| hist_check | text | no | `'NO_HISTORY'` | `WITHIN`, `ABOVE`, `BELOW`, `NO_HISTORY` | Price compared with history |
| price_source | text | no | `'TARIFF'` | `TARIFF`, `HISTORY_FALLBACK` | Where the base price came from |
| status | text | no | `'DRAFT'` | `DRAFT`, `SHOWN`, `PENDING_APPROVAL`, `APPROVED`, `ACCEPTED`, `DECLINED`, `EXPIRED`, `WITHDRAWN` | Quote state |
| decision_reasons | jsonb | no | `'[]'` | | Why the quote waits for approval: list of `{code, message, step}` (docs/pricing_rules.md) |
| approved_by | text | yes | | FK `app.web_user`; set together with `approved_at` | Who approved |
| approved_at | timestamptz | yes | | | When approved |
| shown_at | timestamptz | yes | | | First shown to the customer |
| accepted_at | timestamptz | yes | | | When the customer accepted |
| xlsx_path | text | yes | | | Path of the Excel file |
| pdf_path | text | yes | | | Path of the PDF file |
| public_token | text | yes | | unique, at least 32 characters | Secret token for the customer's download link |
| engine_version | text | no | | | Pricing engine version that calculated it |
| calc_trace | jsonb | no | `'{}'` | | Calculation trace: engine version, request, snapshot rows, one entry per step; `engine.recompute()` must reproduce the quote from it (docs/pricing_engine.md) |
| created_at | timestamptz | no | `now()` | | Row created |
| updated_at | timestamptz | no | `now()` | trigger | Row last changed |

### quote.quote_line
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 7 by `pricing_engine/store.py`)
- **Grain:** one charge line of one quote version
- **Primary key:** `(quote_id, version, line_no)`; FK `(quote_id, version)` to `quote.quote`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| quote_id | text | no | | FK part | Quote number |
| version | smallint | no | | FK part | Quote version |
| line_no | smallint | no | | `> 0` | Line number |
| charge_code | text | no | | code from `ref.charge_type` | Kind of charge, e.g. `BASE_FREIGHT`, `DIESEL` |
| description | text | no | | | Text printed on the quote |
| basis | text | no | | `PER_100KG`, `PER_KG`, `PER_LDM`, `PER_PALLET`, `PER_KM`, `PERCENT`, `FLAT` | How the amount is calculated |
| rate | numeric(12,4) | no | | | Rate applied |
| quantity | numeric(12,3) | no | | `> 0` | Quantity the rate is applied to |
| unit | text | no | | | Unit of the quantity, e.g. `100kg`, `km`, `%` |
| amount_eur | numeric(12,2) | no | | | Line amount (negative for a discount) |
| source_rule_id | text | yes | | | Rule, contract or history row used (surcharge id, contract id, floater band, `HISTORY/...`) |
| source_tariff_line_id | text | yes | | | Price list line used (`STD-20260101/7/2000`, `PART_LOAD-...`, `FTL-...`) |
| vat_rate | numeric(6,2) | no | | `0..100` | VAT rate for this line |

### quote.quote_event
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 7 by `pricing_engine/store.py`)
- **Grain:** one thing that happened to one quote version
- **Primary key:** `event_id`; FK `(quote_id, version)` to `quote.quote`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| event_id | bigint identity | no | generated | | Running number |
| quote_id | text | no | | FK part | Quote number |
| version | smallint | no | | FK part | Quote version |
| event | text | no | | `SHOWN`, `PDF_DOWNLOADED`, `XLSX_DOWNLOADED`, `ACCEPTED`, `DECLINED`, `APPROVED`, `EXPIRED`, `REMINDER_SENT`, `WITHDRAWN`, `REJECTED` (last two V021) | What happened; WITHDRAWN `detail.reason`: `REPLACED` (new version), `OTHER_OPTION_ACCEPTED`; REJECTED: analyst reason and customer message |
| user_id | text | yes | | FK `app.web_user` | Who did it; empty for guests or the system |
| at | timestamptz | no | `now()` | | When it happened |
| detail | jsonb | no | `'{}'` | | Additional facts |

### quote.quote_outcome
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 11)
- **Grain:** the final business result of one quote
- **Primary key:** `quote_id`; FK `(quote_id, version)` to `quote.quote`
- **Extra rule:** a `LOST` outcome needs a reason

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| quote_id | text | no | | FK part | Quote number |
| version | smallint | no | | FK part | Version that was decided |
| outcome | text | no | | `WON`, `LOST` | Result |
| reason | text | yes | | `PRICE`, `TRANSIT_TIME`, `SERVICE`, `OTHER`; required when `LOST` | Main reason |
| reason_text | text | yes | | | Explanation |
| competitor_price_eur | numeric(12,2) | yes | | `> 0` | Competitor's price, if known |
| decided_at | timestamptz | no | `now()` | | When the result was recorded |

---


### quote.quote_document
- **Owner:** SQL migrations (V026) · **Phase:** 11 (decision 120)
- **Grain:** one generated document (PDF or Excel) of one quote version in one language
- **Primary key:** `(quote_id, version, kind, language)`; FK `(quote_id, version)` -> `quote.quote`
- **Filled by:** the quote API on the first download (`quote_api/documents/store.py`); the file lies below `quotes/`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| quote_id | text | no | | | Quote number |
| version | integer | no | | | Quote version the document shows |
| kind | text | no | | `PDF`, `XLSX` | Document type |
| language | text | no | | `de`, `en` | Language |
| path | text | no | | relative, no `..` | Path below the quotes folder, e.g. `2026/Q-2026-000088-v1-de.pdf` |
| sha256 | char(64) | no | | lowercase hex | SHA-256 of the file, checked before every download |
| size_bytes | integer | no | | > 0 | File size |
| created_at | timestamptz | no | `now()` | | When the file was generated |

V026 also created `app.captcha_used` for a guest captcha; V027 removed it again (no captcha, decision 119).

## Schema `silver`: cleaned data
- **Owner:** dbt models · **Phase:** 4 (postcodes), 6 (everything else)
- Typed, checked and matched data built from bronze. **Every phase 6 model** carries lineage
  (`load_id`, `source_file`, row or cell / block, `logical_key`, `file_version`) and data
  quality columns `dq_status` (`OK`, `WARN`, `ERROR`) and `dq_reasons` (text[]); nothing is
  dropped (decision 59, reasons in `docs/data_quality.md`). Only the latest file version and
  the latest extraction are used, except for sources with validity periods (price lists,
  surcharges, rates, cost rates and extras, toll): they read every version and keep per
  validity period the newest version containing it (decision 92).
- **silver.postal_code_place** (phase 4): one typed row per GeoNames row of the latest load (`load_id` with the newest `load_ts`). Columns: `plz` char(5), `place` text, `state` text, `state_code` text, `district` text, `county` text, `county_code` text, `lat` / `lon` numeric(9,6), `accuracy` smallint (empty source value -> NULL), `source_row` integer, `load_id` uuid. Empty strings become NULL.
- **silver.postal_code_located** (phase 4): one row per postcode with at least one located place (GeoNames accuracy present). Columns: `plz`, `primary_city`, `all_places` text[], `lat` / `lon` numeric(9,6), `accuracy`, `place_count`. Only located places are used, so organisation names cannot appear (decision 39).

| Model (phase 6) | Grain | Main columns |
|---|---|---|
| `file_version` | one successfully loaded file version | load_id, source_name, logical_key, file_version, number_locale, is_latest |
| `extraction_latest` | the extractor run used per latest file version and extractor | extraction_id, load_id, extractor, extractor_version |
| `extraction_versions` | the extractor run per file version (every version) and extractor; read by the sources with validity periods (decision 92) | extraction_id, load_id, extractor, logical_key, file_version, is_latest |
| `customer_source` | one row of a customer file (latest versions) | customer_no, name, street, plz (repaired), city, contact, email, phone, payment_terms_days, customer_group, credit_limit, status, is_duplicate |
| `customer_master` | one customer number (ERP first, else old system) | customer_no, name, legal_form, address, group, terms, status, in_erp_file, in_legacy_file |
| `customer_known_name` | one name a customer is known by in the customer files | customer_no, name, normalized_name |
| `customer_match_decision / customer_match` | one name found in shipment files or contracts | raw_name, match_method (MANUAL, CUSTOMER_NO, NORMALIZED_NAME, TYPO, FUZZY, REVIEW, AMBIGUOUS, UNMATCHED), customer_no, match_confidence, candidate and second candidate with scores, typo_distance and typo_second_distance, needs_review |
| `contract` | one contract document | contract_id, customer_no, validity, price_basis, tariff_ref, discount_pct, diesel and toll terms, payment_terms_days, min_confidence, patterns, evidence, refs, needs_review |
| `tariff` | one price table (price list version) | tariff_id, tariff_ref, owner, owner_ref, name, valid_from (after overlap adjustment), valid_to, stated_from, minimum_charge, validity texts, footnotes |
| `tariff_line` | one price | tariff_line_id, tariff_id, zone, kg_from, kg_to (gap closed), kg_to_label, unit, unit_source, price, on_request, original texts |
| `ftl_rate / part_load_rate` | one rate | validity, vehicle, km_from, km_to, price_per_km / price_per_ldm, min_price |
| `surcharge` | one charge per catalogue row and version (Hebebühne: two) | charge_code, calc_method, value, min_amount, trigger, validity, original texts |
| `diesel_index / diesel_floater_band` | one month / one band | month, price_eur_per_l / price_from, price_to, surcharge_pct |
| `toll_rate` | one toll rate | weight_class, axles, emission_class, co2_class, ct_per_km, valid_from, valid_to |
| `subcontractor / cost_rate / cost_extra` | one subcontractor / purchase price / extra cost | sub_id, areas / service_type, zone, kg or km band, unit, cost / charge_code, value, version |
| `shipment` | one row of a shipment file (latest versions; duplicates kept) | shipment_no, ship_date, customer_no, match_method, postcodes (repaired), service_type, service_level, packaging, pallets, weights, volume, ldm (recalculated if missing), zone, amounts, is_duplicate, is_counted, original texts |
| `shipment_extra` | one item of a shipment's extras text | shipment_no, position, label, charge_code, quantity, unit_amount, amount (sign corrected), stated_amount |
| `shipment_priced` | one counted shipment | net_freight, measure, measure_value, list_measure_value, standard_factor (standard list price / price of the list used, decision 90), band_code, is_per_shipment_price, road_km, zone_calculated, contract_id, tariff_id, list_base_freight, list_deviation_pct, is_list_price_outlier, extras_total |
| `invoice_line / invoice_check` | one invoice line | invoice_no, invoice_date, customer_no, shipment_no, net, vat, gross / invoiced_net, agreed_net, difference, reason_guess, needs_review |
| `review_candidate` | one problem that needs a person | entity, entity_id, reason_code, detail (synced to ops.review_queue) |
| `customer_snapshot (snapshot)` | one customer version (SCD2) | customer master columns + dbt_valid_from, dbt_valid_to, dbt_scd_id |

## Schema `gold`: reporting
- **Owner:** dbt models (`dbt_project/models/gold/`, built by `role_transform`) · **Phase:** 12
- **Read by:** `report_reader` (Power BI) - and only gold (V002 default privileges; tested in
  `tests/integration/test_gold.py`). Guide: [powerbi_guide.md](powerbi_guide.md).
- A star schema: every fact key points to a dimension; every dimension has an "unknown"
  row with key -1 (guests, missing lanes, ...). Rebuilt completely by the nightly run
  (`reference_data_nightly`, step gold) with its dbt tests. No contact data (test
  `assert_gold_no_personal_data`); money equals the quote tables (`assert_gold_totals_match_quotes`,
  `assert_gold_line_totals_match`).

### Dimensions

| Table | One row per | Key | Columns |
|---|---|---|---|
| gold.dim_date | day 2024-2030 | `date_key` int YYYYMMDD | `date`, `year`, `quarter`, `month`, `year_month` (YYYY-MM), `month_name_de`, `month_name_en`, `iso_year`, `iso_week`, `weekday` (1 = Monday), `is_weekend` |
| gold.dim_customer | customer version (SCD type 2, from the customer snapshot via `ref.customer`) | `customer_key` int | `customer_no`, `customer_name`, `customer_group`, `plz2`, `city`, `status`, `valid_from`, `valid_to` (empty = current), `is_current`; -1 = guest / unknown |
| gold.dim_lane | pickup area -> delivery area (PLZ2 pair) | `lane_key` int | `from_plz2`, `to_plz2`, `lane` ("20 -> 80"), `km` (median road km of its quotes), `zone` (most frequent zone) |
| gold.dim_service | service level x service type | `service_key` int | `service_level`, `service_level_de`, `service_level_en`, `service_type`, `service_type_de`, `transit_days` |
| gold.dim_charge_type | price line type | `charge_type_key` int | `charge_code`, `name_de`, `name_en`, `category`, `sort_order` |
| gold.dim_status | quote status | `status_key` int | `status`, `status_de`, `status_en`, `outcome_group` (OPEN, WON, LOST), `is_decided` |
| gold.dim_channel | channel | `channel_key` int | `channel` (CUSTOMER, GUEST), `channel_de`, `channel_en` |

### Facts

| Table | One row per | Keys | Measures and attributes |
|---|---|---|---|
| gold.fact_rfq | request (`quote.rfq`) | `rfq_id`; `date_key` (submitted), `pickup_date_key`, `customer_key`, `channel_key`, `lane_key` | `request_status`, `language`, `service_levels_requested`, `lines`, `packages`, `weight_kg`, `options`, `shown_instantly`, `outcome` (WON, LOST, OPEN, NO_PRICE), `is_anonymised`, `submitted_at` |
| gold.fact_quote | quote version (`quote.quote`) | `quote_id` + `version`; `date_key` (created), `customer_key`, `lane_key`, `service_key`, `status_key`, `channel_key` | `status`, `outcome` (WON, LOST, OPEN), `is_latest_version`, `price_source`, `hist_check`, `zone`, `distance_km`, `chargeable_weight_kg`, `ldm`, `net_amount_eur`, `vat_eur`, `gross_amount_eur`, `discount_eur`, `cost_estimate_eur`, `margin_eur`, `margin_pct`, `decision_reasons_count`, `needed_approval`, `approval_result` (APPROVED, REJECTED, PENDING, NOT_NEEDED), `shown_instantly`, `hours_to_quote`, `hours_to_decision`, `created_at`, `shown_at`, `accepted_at` |
| gold.fact_quote_line | price line of a quote version | `quote_id` + `version` + `line_no`; keys of its quote, `charge_type_key` | `charge_code`, `basis`, `rate`, `quantity`, `unit`, `amount_eur`, `vat_rate`, `is_latest_version` |
| gold.fact_review_item | review item (`ops.review_queue`) | `item_id`; `created_date_key`, `resolved_date_key` | `entity`, `reason_code`, `origin` (data_pipeline, quote_api), `is_open`, `resolution` (first word), `hours_open`, `created_at`, `resolved_at` - never the item's detail |
| gold.fact_shipment | counted history shipment (`silver.shipment`) | `shipment_no`; `date_key`, `customer_key`, `lane_key`, `service_key` | `zone`, `pallets`, `actual_kg`, `chargeable_kg`, `ldm`, `base_freight`, `discount`, `net_freight`, `diesel`, `toll`, `net_total`, `cost`, `margin_eur`, `margin_pct`, `dq_status` |
| gold.fact_invoice | invoice line checked against the agreed price (`silver.invoice_check`) | `invoice_no`, `shipment_no`; `date_key`, `customer_key` | `invoiced_net`, `agreed_net`, `difference` (invoiced - agreed), `difference_pct`, `has_difference`, `reason_guess`, `needs_review`, `dq_status` |

### KPI views

| View | Grain | Measures |
|---|---|---|
| gold.kpi_daily_requests | day | `requests`, `customer_requests`, `guest_requests`, `priced_requests`, `shown_instantly`, `instant_share_pct` |
| gold.kpi_time_to_quote | month | `quotes_shown`, `hours_to_quote_p50`, `hours_to_quote_p90`, `decisions`, `hours_to_decision_p50`, `hours_to_decision_p90` |
| gold.kpi_approval_rate | month | `needed_approval`, `approved`, `rejected`, `pending`, `approval_rate_pct` (approved / decided) |
| gold.kpi_win_rate | month x channel | `requests`, `won`, `lost`, `open`, `no_price`, `win_rate_pct` (won / (won + lost)) |
| gold.kpi_margin_by_lane_service | lane x service | `quotes`, `avg_margin_pct`, `margin_eur`, `net_eur` (current quote versions) |
| gold.kpi_history_deviation | month | `quotes`, `within`, `below`, `above`, `no_history`, `deviation_share_pct` |
| gold.kpi_invoice_differences | month | `invoice_lines`, `with_difference`, `difference_share_pct`, `difference_eur`, `invoiced_too_much_eur`, `invoiced_too_little_eur` |

### Phase 12 changes to other schemas (V029, V030)

| Table | Change |
|---|---|
| ops.email_outbox | templates `ANALYST_REMINDER`, `MORNING_SUMMARY`, `JOB_FAILURE`, `PRICE_ALERT`; recipients `ANALYST`, `ADMIN`; `next_attempt_at` timestamptz (retries with backoff); api_user may update status, sent_at, attempts, last_error, next_attempt_at |
| quote.rfq | `language` text (de, en: e-mails to the requester), `anonymised_at` timestamptz (guest data retention) |
| quote.quote_event | event `ANONYMISED` |
| grants | role_transform reads quote, ops.review_queue, ops.email_outbox and some columns of app.web_user (gold models); role_api reads ops.run_summary and ops.load_log (job reports) |
