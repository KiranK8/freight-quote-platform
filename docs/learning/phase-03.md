# Phase 3 study notes: business rules and reference lists

## The big picture
The pricing engine (phase 7) will contain no business numbers. It asks the database
"which values are valid on the price date?" and calculates with them. Phase 3 put those
values into the database: parameters from YAML files (validated, versioned, with a
status) and reference lists from CSV files (dbt seeds, tested).

## Concepts in simple words
| Concept | Meaning |
|---|---|
| Business rule | A fixed number or decision the price depends on, apart from the tariff: kg per m3, groupage limits, minimum margin, VAT, quote validity. |
| Never hard-coded | Values in code are invisible to the business, have no history and break old quotes when changed. |
| Version / validity period | A value is valid `[valid_from, valid_to)`: start day included, end day excluded. A change ends the old version and adds a new one. |
| Version in use | `valid_from` is today or earlier: quotes may already use it, so its value is protected. |
| Price date | The date whose values a quote uses; stored on the quote so it can be recalculated later. |
| Value status | `ASSUMPTION` (still to confirm) or `CONFIRMED`; plus `source_note` saying where the value comes from. |
| Size band `(from, to]` | Over `from`, up to and including `to` ("bis 500 kg" includes 500 kg). |
| YAML | Human-readable settings format: `key: value`, indentation with spaces, `-` for list entries, `#` comments. |
| Pydantic | Python library that checks data against models (types, ranges, own rules) and collects all errors. |
| Diff | The difference between what the YAML says and what the database has: NEW, CHANGED, CLOSED, REMOVED, UNCHANGED. |
| Dry run | Show what would happen without writing anything. |
| Idempotent | Running the loader twice gives the same result; the second run writes nothing. |
| dbt | Tool that builds and tests tables in the database from files in a project folder. |
| dbt seed | A small CSV file that `dbt seed` loads into a table. |
| dbt data test | A query that looks for bad rows; any row found means the test fails. |
| Profile / `env_var()` | Where dbt reads the connection; `env_var()` takes values from environment variables, so no password is in the file. |
| `generate_schema_name` | Macro that makes dbt use the schema we name (`ref`) instead of joining it with the profile schema (`silver_ref`). |
| Default privileges | Permissions new tables of a given owner receive automatically; dbt tables belong to `role_transform`, so `api_user` can read them. |
| Normalised name | Lower case, trimmed spelling used for matching aliases ("  Dieselfloater " -> `dieselfloater`). |

## Which rule belongs to which calculation step
| Step | What | Rules |
|---|---|---|
| 1 | Recognise packaging and charges | `packaging_alias`, `packaging_type`, `charge_alias` |
| 2 | Volume weight = m3 x `CBM_TO_KG` | 5.76 m3 x 250 = 1,440 kg |
| 3 | Loading metres = length x width / `LDM_DIVISOR` (x `STACKABLE_LDM_FACTOR` if stackable) | 0.4 x 4 = 1.6 ldm |
| 4 | Loading-metre weight = ldm x `LDM_TO_KG` | 1.6 x 1,500 = 2,400 kg |
| 5 | Chargeable weight = highest of real, volume, ldm weight; groupage rounded up to `GROUPAGE_ROUND_KG` | max(1,450; 1,440; 2,400) = 2,400 kg |
| 6 | Service type: first priority whose kg and ldm limits fit | GROUPAGE |
| 7 | Plausibility: `TRUCK_LDM`, `TRUCK_MAX_KG` | fits |
| 8 | Price lines | `charge_type`, `service_level` |
| 9 | Historical price check | `history_rule`, `history_weight_band` (band 2000-2500 kg) |
| 10 | Margin check, approval | `margin_policy` (GROUPAGE 12 %, 5,000 EUR) |
| 11 | VAT on the price date | `vat_rate` (19 %) |
| 12 | Quote document | `quote_settings`, `quote_terms`, `company_profile` |

## Commands used
| Command | What it does |
|---|---|
| `python scripts\migrate.py` | applied V009 (rule tables, status, view) and V010 (repeatable config loads) |
| `python -X utf8 -c "from common.rules_schema import load_rules_config; load_rules_config()"` | validate the YAML files only |
| `python scripts\load_business_rules.py --dry-run` | show the difference, write nothing |
| `python scripts\load_business_rules.py` | load the rules in one transaction, log in `ops.load_log` |
| `python scripts\load_business_rules.py --allow-history-change` | also change versions in use (corrections only) |
| `pip index versions <package>` | list available versions of a package |
| `pip check` | check installed packages for conflicts |
| `.\scripts\dbt.ps1 debug` | check dbt installation, profile and connection |
| `.\scripts\dbt.ps1 seed` | load the CSV lists into `ref` |
| `.\scripts\dbt.ps1 test` | run the dbt data tests |
| `.\scripts\dbt.ps1 docs generate` / `docs serve` | build and show the documentation site |
| `pytest tests\unit -v` | validator tests without database |
| `pytest -m db -v` | database tests (rolled back) |
| `SELECT * FROM ref.v_rules_current;` | all values valid today with status |

## Common errors and fixes
| Error | Fix |
|---|---|
| `must be a number written with a dot ...` | write `2.4`, not `2,4` or `"2.4"` |
| `must be a date written as YYYY-MM-DD` | `2026-11-01`, without quotes |
| `(overlap)` / `(gap)` between versions | `valid_to` of the earlier version = `valid_from` of the next |
| `duplicate key` / `line N` | a key appears twice or the indentation is wrong (spaces, no tabs) |
| `must be written in quotes` (postcode) | `postal_code: "01067"` |
| `REFUSED ... (marked !!)` | a version in use was changed: end it and add a new version |
| `Env var required but not provided` | run dbt through `.\scripts\dbt.ps1` |
| dbt test fails `relationships_...` | an alias points to a code that does not exist in the main list |
| `permission denied` for `api_user` on a seed | the table must belong to `role_transform` (check `pg_tables.tableowner`) |
| The pre-commit hook blocks a harmless code line | a function or word contains a blocked letter sequence; rename or rephrase (for whole-text regex checks use `re.match(r"...\Z")`) |

## 10 questions to answer about phase 3
1. Why must business values never be written into the code?
2. What does `[valid_from, valid_to)` mean, and how do you change a value from next month?
3. Why does the loader refuse to change a version whose `valid_from` is in the past, and what is allowed instead?
4. What is the difference between `ASSUMPTION` and `CONFIRMED`, and where do you see all open assumptions?
5. Which values live in YAML and which in dbt seeds, and why?
6. What does Pydantic check that YAML itself cannot, and give three examples of caught mistakes?
7. What does the loader print in a dry run, and what does "idempotent" mean for the second run?
8. Why does dbt need `scripts\dbt.ps1`, and what does `generate_schema_name` fix?
9. Why can `api_user` read the seed tables without an extra grant?
10. Walk through the example shipment: how do 4 Euro pallets of 1,450 kg become 2,400 kg chargeable weight and the service type GROUPAGE?
