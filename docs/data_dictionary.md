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
| dbt models (phase 4) | `silver.postal_code_place`, `silver.postal_code_located`; `ref.postal_code`, `ref.plz_area_centroid`, `ref.postal_code_source`, `ref.depot_coverage` (moved from phase 6, decision 30) |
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

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| load_id | uuid | no | `gen_random_uuid()` | | Unique id of this load attempt; copied to every bronze row it writes |
| file_name | text | no | | | Name of the source file |
| file_hash | char(64) | no | | SHA-256 hex | SHA-256 of the file content; identifies the same file under any name |
| source_type | text | no | | `CUSTOMER`, `CONTRACT_TEXT`, `TARIFF_EXCEL`, `FTL_RATE`, `SURCHARGE`, `SHIPMENT_HISTORY`, `DIESEL_INDEX`, `TOLL_RATE`, `POSTAL_CODE`, `CONFIG` | Kind of source; decides the target bronze table (`CONFIG` = business rule YAML files, V009) |
| rows_loaded | integer | yes | | `>= 0` | Number of rows written; empty while the load is running |
| status | text | no | `'STARTED'` | `STARTED`, `SUCCESS`, `FAILED`, `SKIPPED_DUPLICATE` | Result of the load |
| message | text | yes | | | Error text or remark |
| load_ts | timestamptz | no | `now()` | | When the load started |

### ops.review_queue
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 7)
- **Grain:** one item that needs a human decision
- **Primary key:** `item_id`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| item_id | bigint identity | no | generated | | Running number of the review item |
| entity | text | no | | `RFQ`, `QUOTE`, `TARIFF`, `CUSTOMER`, `SHIPMENT`, `OTHER` | Kind of record that needs review |
| entity_id | text | no | | | Id of that record (e.g. rfq id or quote id) |
| reason_code | text | no | | upper-case code | Why it needs review, e.g. `ABOVE_AUTO_LIMIT`, `UNKNOWN_PLZ` |
| detail | jsonb | no | `'{}'` | | Additional facts for the reviewer |
| created_at | timestamptz | no | `now()` | | When the item was created |
| assigned_to | text | yes | | | User id of the person handling it |
| resolved_at | timestamptz | yes | | set together with `resolution` | When it was resolved; empty = open |
| resolution | text | yes | | set together with `resolved_at` | What was decided |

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
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 12)
- **Grain:** one run of one scheduled workflow (Airflow DAG)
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

Append-only: rows are inserted, never updated or deleted. All source columns are
`text` so that nothing is lost or rejected on the way in; cleaning happens in silver.

### Metadata columns (in every bronze table)

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| load_id | uuid | no | | FK `ops.load_log` (except `raw_rfq_request`) | Load attempt that wrote this row |
| load_ts | timestamptz | no | `now()` | | When the row was written |
| source_file | text | no | | | Source file name |
| file_hash | char(64) | no | | SHA-256 hex | SHA-256 of the source file |
| row_number | integer | no | | `>= 1` | Position of the row in the source file |
| raw_payload | jsonb | no | | | The complete original row as JSON |

- **Primary key (all bronze tables):** `(load_id, row_number)`
- **Grain:** one row (or cell, paragraph) of one loaded source file
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 6)

### bronze.raw_customer
Customer master data export.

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
| payment_terms | text | yes | Payment terms as text |

### bronze.raw_contract_text
Text extracted from customer contract documents, one paragraph or table per row.

| Column | Type | Null | Meaning |
|---|---|---|---|
| file_name | text | yes | Contract document name |
| page | text | yes | Page number |
| paragraph_text | text | yes | Paragraph text |
| table_cells | text | yes | Table content as text, if the row comes from a table |

### bronze.raw_tariff_excel
Tariff workbooks, one cell per row.

| Column | Type | Null | Meaning |
|---|---|---|---|
| sheet | text | yes | Worksheet name |
| header_row | text | yes | Row number of the header the cell belongs to |
| cell_ref | text | yes | Cell address, e.g. `C7` |
| cell_value | text | yes | Cell content as text |

### bronze.raw_ftl_rate
Full truck load price list.

| Column | Type | Null | Meaning |
|---|---|---|---|
| km_band | text | yes | Distance band, e.g. `0-100` |
| vehicle_type | text | yes | Vehicle type |
| price | text | yes | Price as delivered |

### bronze.raw_surcharge
Surcharge list.

| Column | Type | Null | Meaning |
|---|---|---|---|
| name | text | yes | Surcharge name as delivered |
| value | text | yes | Amount or percentage |
| basis | text | yes | What the value applies to |

### bronze.raw_shipment_history
Past shipments with invoiced amounts.

| Column | Type | Null | Meaning |
|---|---|---|---|
| shipment_no | text | yes | Shipment number |
| ship_date | text | yes | Shipping date |
| customer | text | yes | Customer number or name |
| from_plz | text | yes | Pickup postcode |
| to_plz | text | yes | Delivery postcode |
| service | text | yes | Service as delivered |
| kg | text | yes | Weight in kg |
| ldm | text | yes | Loading metres |
| pallets | text | yes | Number of pallets |
| base_freight | text | yes | Base freight amount |
| diesel | text | yes | Diesel surcharge amount |
| toll | text | yes | Toll amount |
| extras | text | yes | Other surcharges |
| net_total | text | yes | Net invoice total |
| cost | text | yes | Internal cost |

### bronze.raw_diesel_index
Published diesel price index.

| Column | Type | Null | Meaning |
|---|---|---|---|
| period | text | yes | Period, e.g. `2026-09` |
| price | text | yes | Index value or price |
| unit | text | yes | Unit, e.g. `EUR/l` |
| source_url | text | yes | Where the value was published |

### bronze.raw_toll_rate
Road toll rates.

| Column | Type | Null | Meaning |
|---|---|---|---|
| weight_class | text | yes | Vehicle weight class |
| axles | text | yes | Number of axles |
| emission_class | text | yes | Euro emission class |
| co2_class | text | yes | CO2 class |
| ct_per_km | text | yes | Rate in cent per km |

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
| rule_code | text | no | | upper-case code | Code, e.g. `CBM_TO_KG`, `LDM_TO_KG`, `TRUCK_LDM` |
| value | numeric(12,4) | no | | `> 0` | Factor value |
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
| ref.postal_code | one German postcode | `plz` | `plz` char(5); `primary_city` text (from located places: name that starts the most other names, else first listed; without located places: the area's main city); `all_places` text[] (located place names only; empty without located places); `state` text (empty for 87491); `county` text; `lat` / `lon` numeric(9,6) (centroid of the located places, else the area centre); `location_accuracy` text (`EXACT`, `PLZ3_CENTROID`, `PLZ2_CENTROID`); `plz2`, `plz3` text; `is_island`, `island_surcharge` boolean; `review_required` boolean, `review_reason` text (from `ref.postcode_exception`); `accuracy` smallint (lowest GeoNames accuracy of the located places); `has_located_place` boolean; `place_count` bigint (located places) |
| ref.plz_area_centroid | one PLZ3 or PLZ2 area | `(level, area)` | `level` text (`PLZ3`, `PLZ2`), `area` text, `lat` / `lon` numeric(9,6) (average of the centroids of `silver.postal_code_located`), `postcode_count` bigint, `main_city` text |
| ref.postal_code_source | the postcode load in use (one row) | `load_id` | `load_id` uuid (ops.load_log), `loaded_at` timestamptz, `source_file` text, `source_rows` bigint; compared with `ref.distance_cache.postcode_load_id` (decision 38) |
| ref.depot_coverage | one postcode area served by a depot | `plz2` | `plz2` text, `depot_id` text, `depot_name` text, `depot_plz` text |

### dbt-owned ref tables (columns defined in their phase)

| Table | Owner | Phase | Purpose |
|---|---|---|---|
| ref.charge_type | dbt seed | 3 | List of charge codes (base freight, diesel, toll, Avis, tail-lift, ...) |
| ref.charge_alias | dbt seed | 3 | Alternative spellings of charges in source files, mapped to charge codes |
| ref.packaging_type | dbt seed | 3 | Packaging codes (Euro pallet, industrial pallet, parcel, ...) with standard dimensions |
| ref.packaging_alias | dbt seed | 3 | Alternative spellings of packaging in requests and source files, mapped to packaging codes |
| ref.service_level | dbt seed | 3 | Service levels (standard, express, fixed date, ...) |
| ref.customer | dbt model | 6 | Cleaned customer master data |
| ref.customer_contact | dbt model | 6 | Contact persons per customer |
| ref.customer_alias | dbt model | 6 | Alternative customer names used in source files |
| ref.customer_contract | dbt model | 6 | Contract terms per customer (tariff, discounts, validity) |
| ref.tariff | dbt model | 6 | Tariff headers (name, validity, customer or standard) |
| ref.tariff_line | dbt model | 6 | Tariff prices per zone and weight band |
| ref.ftl_rate | dbt model | 6 | Full truck load prices per distance band and vehicle |
| ref.surcharge_rule | dbt model | 6 | Surcharge rules (amount or percent, basis, conditions) |
| ref.diesel_index | dbt model | 6 | Diesel price index per period |
| ref.diesel_floater_band | dbt model | 6 | Diesel price bands mapped to surcharge percentages |
| ref.toll_rate | dbt model | 6 | Toll rates per vehicle class |
| ref.cost_rate | dbt model | 6 | Internal cost rates for margin calculation |
| ref.lane_price_history | dbt model | 6 | Historical price statistics per lane (from-zone to to-zone) |
| ref.lane_price_history_detail | dbt model | 6 | Historical shipments behind each lane statistic |

---

## Schema `app`: website users and their data

### app.web_user
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 11)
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

### app.customer_domain
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 11)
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
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 9)
- **Grain:** one freight request (RFQ) submitted on the website
- **Primary key:** `rfq_id`; `request_id` unique
- **Extra rules:** a logged-in user or a guest e-mail must be present; `delivery_date >= pickup_date`; ADR requires UN numbers; insurance requires a goods value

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
| pickup_plz | char(5) | no | | PLZ | Pickup postcode |
| pickup_city | text | yes | | | Pickup city |
| pickup_date | date | no | | | Requested pickup date |
| pickup_window | text | yes | | `HH:MM-HH:MM` | Pickup time window |
| delivery_company | text | yes | | | Delivery company |
| delivery_street | text | yes | | | Delivery street |
| delivery_plz | char(5) | no | | PLZ | Delivery postcode |
| delivery_city | text | yes | | | Delivery city |
| delivery_date | date | yes | | `>= pickup_date` | Requested delivery date |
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

### quote.rfq_line
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 9)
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
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 9)
- **Grain:** one version of one quote
- **Primary key:** `(quote_id, version)`; `public_token` unique
- **Extra rules:** `gross = net + vat`; `chargeable_weight >= actual_weight`; `valid_until >= price_date`; history percentiles in order; `APPROVED` needs `approved_at`, `ACCEPTED` needs `accepted_at`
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
| price_date | date | no | `current_date` | | Date whose prices (diesel, toll, tariff) were used |
| valid_until | date | no | | `>= price_date` | Last day the quote can be accepted |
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
| decision_reasons | jsonb | no | `'[]'` | | Reasons for approval or rejection decisions |
| approved_by | text | yes | | FK `app.web_user`; set together with `approved_at` | Who approved |
| approved_at | timestamptz | yes | | | When approved |
| shown_at | timestamptz | yes | | | First shown to the customer |
| accepted_at | timestamptz | yes | | | When the customer accepted |
| xlsx_path | text | yes | | | Path of the Excel file |
| pdf_path | text | yes | | | Path of the PDF file |
| public_token | text | yes | | unique, at least 32 characters | Secret token for the customer's download link |
| engine_version | text | no | | | Pricing engine version that calculated it |
| calc_trace | jsonb | no | `'{}'` | | Step-by-step calculation record |
| created_at | timestamptz | no | `now()` | | Row created |
| updated_at | timestamptz | no | `now()` | trigger | Row last changed |

### quote.quote_line
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 9)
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
| source_rule_id | text | yes | | | Surcharge rule used |
| source_tariff_line_id | text | yes | | | Tariff line used |
| vat_rate | numeric(6,2) | no | | `0..100` | VAT rate for this line |

### quote.quote_event
- **Owner:** SQL migrations · **Phase:** 2 (filled from phase 9)
- **Grain:** one thing that happened to one quote version
- **Primary key:** `event_id`; FK `(quote_id, version)` to `quote.quote`

| Column | Type | Null | Default | Rule | Meaning |
|---|---|---|---|---|---|
| event_id | bigint identity | no | generated | | Running number |
| quote_id | text | no | | FK part | Quote number |
| version | smallint | no | | FK part | Quote version |
| event | text | no | | `SHOWN`, `PDF_DOWNLOADED`, `XLSX_DOWNLOADED`, `ACCEPTED`, `DECLINED`, `APPROVED`, `EXPIRED`, `REMINDER_SENT` | What happened |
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

## Schema `silver`: cleaned data
- **Owner:** dbt models · **Phase:** 6
- Typed, cleaned and de-duplicated versions of the bronze tables; the general pattern is defined in phase 6.
- **silver.postal_code_place** (phase 4): one typed row per GeoNames row of the latest load (`load_id` with the newest `load_ts`). Columns: `plz` char(5), `place` text, `state` text, `state_code` text, `district` text, `county` text, `county_code` text, `lat` / `lon` numeric(9,6), `accuracy` smallint (empty source value -> NULL), `source_row` integer, `load_id` uuid. Empty strings become NULL.
- **silver.postal_code_located** (phase 4): one row per postcode with at least one located place (GeoNames accuracy present). Columns: `plz`, `primary_city`, `all_places` text[], `lat` / `lon` numeric(9,6), `accuracy`, `place_count`. Only located places are used, so organisation names cannot appear (decision 39).

## Schema `gold`: reporting
- **Owner:** dbt models · **Phase:** 12
- All tables are defined in phase 12: facts and dimensions for Power BI (quotes, conversion, margins, lanes).
