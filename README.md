# freight-quote-platform

A freight quote system for **German domestic road freight**, priced in **EUR**.
Customers submit a freight request on a website and immediately receive a priced
quote, downloadable as PDF and Excel. Behind the website sits a small data platform
that prepares reference data (postcodes, zones, distances, tariffs, surcharges) and
feeds reporting.

The company used in all documents is a placeholder whose name and data are defined
only in `config/company.yaml`.

**Version 1.0.0** - all 12 phases done ([CHANGELOG.md](CHANGELOG.md)). Start here:

| I want to ... | Read |
|---|---|
| set it up on my computer | [Quick start](#quick-start) (one command) |
| understand how it is built | [docs/architecture.md](docs/architecture.md) |
| run and maintain it | [docs/runbook.md](docs/runbook.md) |
| take it over | [docs/handover.md](docs/handover.md) |
| build the Power BI report | [docs/powerbi_guide.md](docs/powerbi_guide.md) |
| learn how it works, phase by phase | [docs/learning/index.md](docs/learning/index.md) |

## Quick start
Prerequisites: Windows 11, Docker Desktop (running), Python 3.12 (`py` launcher), Git,
about 20 GB free disk space.
```powershell
git clone https://github.com/<user>/freight-quote-platform.git
cd freight-quote-platform
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1
```
About 15 minutes the first time. Then open https://localhost:8443 (trust the local
certificate once: [runbook](docs/runbook.md#start-the-stack-phase-11)), log in as
`kunde4711` (password `KEYCLOAK_TEST_PASSWORD` in the generated `.env`). E-mails:
http://127.0.0.1:8025 (Mailpit). Scheduled jobs: http://127.0.0.1:8081 (Airflow).
`scripts\smoke_test.ps1` checks everything again at any time.

## What the system does
1. A customer enters a freight request (RFQ): pickup and delivery postcode, goods,
   weight, pallets or loading metres, and extras such as tail-lift or Avis.
2. The quote API validates the request and calls the pricing engine.
3. The pricing engine determines zone and distance, the chargeable weight, the base
   rate and all surcharges (diesel floater, toll, extras), adds margin and VAT, and
   rounds every amount half-up to cents.
4. The quote is stored, shown on the website and offered as PDF and Excel; unusual
   quotes wait for an analyst first.
5. E-mails go out for every step (received, ready, accepted -> sales with the PDF).
6. Every night the reference data is rebuilt and tested; quotes and shipments flow into
   the gold star schema for Power BI.

## Architecture in short
```
sources -> bronze -> silver -> ref -> pricing engine -> quote API -> website / PDF / Excel
                                                            |
                                                            v
                                               quote data -> gold -> reporting
```
- **PostgreSQL** holds seven schemas: `bronze`, `silver`, `ref`, `quote`, `app`,
  `gold`, `ops`.
- **Python** loaders write source data unchanged into `bronze`.
- **dbt** transforms `bronze` into cleaned `silver`, reference data in `ref`, and
  reporting tables in `gold`.
- **Airflow** schedules the nightly build, quote maintenance, backups and checks.
- A **mailer** sends the e-mails the API orders (Mailpit catches them locally).
- The **pricing engine** (Python) is the only place where prices are calculated; the
  browser only displays results.

Details: [docs/architecture.md](docs/architecture.md)

## Tech stack
| Area | Technology | Licence |
|---|---|---|
| Language | Python 3.12 | open source |
| Database | PostgreSQL 16 (Docker image `postgres:16.15-bookworm`), driver psycopg 3 | open source |
| Transformations | dbt Core 1.12 with dbt-postgres | open source |
| Configuration validation | Pydantic 2 | open source |
| Scheduling | Apache Airflow 3.3 (LocalExecutor) | open source |
| E-mail (local) | Mailpit | open source |
| API | FastAPI | open source |
| Website | React + TypeScript | open source |
| Login | Keycloak | open source |
| Documents | WeasyPrint (PDF), openpyxl (Excel) | open source |
| Containers | Docker Engine + Docker Compose | open source (Docker Desktop: free for personal use, proprietary) |
| Tests / lint | pytest, ruff | open source |
| Reporting | Power BI Desktop | free, proprietary |

## Roadmap
| Phase | Topic | Status |
|---|---|---|
| 1 | Project foundation | ✅ done |
| 2 | Database (PostgreSQL in Docker, schemas, roles, core tables) | ✅ done |
| 3 | Business rules and reference lists (YAML, loader, dbt seeds) | ✅ done |
| 4 | Postcodes, zones, distances (GeoNames, zone map, geo module) | ✅ done |
| 5 | Synthetic data (source files with planted issues, ground truth) | ✅ done |
| 6 | Ingestion and dbt (load, extract, clean, publish, reconcile; data quality, review queue) | ✅ done |
| 7 | Pricing engine (16 steps, decision rules, calculation trace, quote storage) | ✅ done |
| 8 | 2027 data, API contract, acceptance test set | ✅ done |
| 9 | Quote API (FastAPI, lifecycle, outbox, Docker, acceptance over HTTP) | ✅ done |
| 10 | Website (React + TypeScript: request form, quotes, guest links, analyst screens) | ✅ done |
| 11 | Login (Keycloak), PDF/Excel quotes, HTTPS (Caddy), security review | ✅ done |
| 12 | Automation (Airflow), e-mails (outbox, mailer), gold reporting, Power BI guide, one-command setup, handover | ✅ done |

Details per phase: [docs/phases.md](docs/phases.md)

## Prerequisites (manual setup)
The one-command setup above does all of this. By hand:

- Windows 11 with PowerShell (other systems work with equivalent commands)
- Git
- Python 3.12 (via the `py` launcher on Windows)
- Docker Desktop (from phase 2)
- Node.js LTS and npm (from phase 10)
- About 20 GB of free disk space

## Setup
```powershell
# 1. Clone the repository
git clone https://github.com/<user>/freight-quote-platform.git
cd freight-quote-platform

# 2. Create and activate the virtual environment
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt

# 3. Create the local environment file and fill in real values
#    (one strong password per database user)
Copy-Item .env.example .env

# 4. Start the database, create the structure and the login users
docker compose up -d
python scripts\migrate.py
python scripts\create_db_users.py

# 5. Load the business rules, the postcodes and build the reference data
python scripts\load_business_rules.py
#    download https://download.geonames.org/export/zip/DE.zip
#    to data\raw\geonames\<YYYY-MM-DD>\DE.zip, then:
python -m ingestion.loaders.geonames
.\scripts\dbt.ps1 build

# 6. Generate the synthetic company data and check it against the manifest
python -m data_generator.cli generate
python -m data_generator.cli verify

# 7. Run the data pipeline: load, extract, dbt build, review queue, reconciliation
python scripts\run_pipeline.py

# 8. Run the checks
ruff check .
pytest
.\scripts\dbt.ps1 test
```
If activation fails with "running scripts is disabled", run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Business rules
Parameters (conversion factors, service type limits, margins, VAT, quote settings,
historical price check) live in `config/business_rules.yaml`, company data in
`config/company.yaml`, quote terms in `config/quote_terms.yaml`. Every value has a
validity period and a status (`ASSUMPTION` or `CONFIRMED`).

| Task | Command |
|---|---|
| Show what would change | `python scripts\load_business_rules.py --dry-run` |
| Load (validated, one transaction, logged) | `python scripts\load_business_rules.py` |
| Values valid today | `SELECT * FROM ref.v_rules_current;` |

Values already in use are never overwritten: end the version and add a new one
([docs/how_to_change_a_rule.md](docs/how_to_change_a_rule.md)). All values:
[docs/business_rules.md](docs/business_rules.md); still to confirm:
[docs/open_questions.md](docs/open_questions.md).

## dbt
dbt connects as `dbt_runner`; always run it through `scripts\dbt.ps1`, which loads `.env`.

| Task | Command |
|---|---|
| Check installation and connection | `.\scripts\dbt.ps1 debug` |
| Load the reference lists (seeds) into `ref` | `.\scripts\dbt.ps1 seed` |
| Run the data tests | `.\scripts\dbt.ps1 test` |
| Documentation site | `.\scripts\dbt.ps1 docs generate`, then `.\scripts\dbt.ps1 docs serve --port 8081 --host 127.0.0.1` |

## Database
PostgreSQL runs in Docker as container `freight-db`, reachable only from this computer
on `127.0.0.1:5432` (port from `.env`). Data lives in the Docker volume `freight_pgdata`.

| Task | Command |
|---|---|
| Start / status / log | `docker compose up -d` · `docker compose ps` · `docker compose logs db --tail 50` |
| Stop / start again (data kept) | `docker compose stop` · `docker compose start` |
| Migration status / apply | `python scripts\migrate.py --status` · `python scripts\migrate.py` |
| Create or update login users | `python scripts\create_db_users.py` |
| Database tests | `pytest -m db -v` |
| Backup / restore test | `.\scripts\backup_db.ps1` · `.\scripts\restore_db.ps1` |
| Delete everything and start fresh | `.\scripts\reset_db.ps1` (asks you to type RESET, backs up first) |
| SQL console | `docker exec -it freight-db psql -U <admin user> -d freight` |

**Structure changes** are made only through new files in `sql/migrations/`
(`V###__name.sql`); an applied migration is never edited.

**DBeaver**: new PostgreSQL connection with host `127.0.0.1` (not `localhost`, which
is slow on Windows), port `5432`, database `freight`, the admin user and password from
`.env`; allow the driver download. Column descriptions appear under Properties → Columns,
the ER diagram via right-click on a schema → View Diagram.

**Database users** (least privilege, details in [docs/decisions.md](docs/decisions.md)):

| Login user | Group role | May |
|---|---|---|
| `ingest_writer` | `role_ingest` | insert and read `bronze`, write `ops.load_log` |
| `dbt_runner` | `role_transform` | read `bronze`, build `silver`, `ref`, `gold` |
| `api_user` | `role_api` | read `ref`, read and write `quote` and `app` |
| `report_reader` | `role_report` | read `gold` only |

Design and diagrams: [docs/data_dictionary.md](docs/data_dictionary.md),
[docs/data_model.md](docs/data_model.md), daily operation and troubleshooting:
[docs/runbook.md](docs/runbook.md).

Entity-relationship diagrams (interactive, open in the browser):
[all schemas](docs/erd/database_erd.html), [ref only](docs/erd/ref_erd.html)
(`python scripts\generate_erd.py` rebuilds them, see [docs/erd/README.md](docs/erd/README.md)).

## Folder overview
| Folder | Content | Phase |
|---|---|---|
| `config/` | company data, business rules, quote terms, source catalogue and file layouts (YAML) | 1, 3, 6 |
| `sql/migrations/` | versioned database migrations (`V###__name.sql`) | 2+ |
| `backups/` | database backups (not in Git) | 2+ |
| `data/` | local raw and processed data (not in Git) | 4-6 |
| `data_generator/` | synthetic data generator, its settings and expected manifest | 5 |
| `ground_truth/` | hand-checked reference quotes (the generated ground truth lives in `data/ground_truth/`) | 8 |
| `ingestion/` | load framework, readers and layout extractors (files -> `bronze`) | 4, 6 |
| `dbt_project/` | dbt project: seeds, macros, snapshot, silver, ref and gold models, tests, exposure | 3, 4, 6, 12 |
| `pricing_engine/` | price calculation | 7 |
| `quote_api/` | FastAPI application | 9, 11 |
| `common/` | shared code, e.g. configuration loader | 1+ |
| `web/` | React + TypeScript website | 10, 11 |
| `airflow/` | Airflow image and the six DAGs (`dags/`) | 12 |
| `jobs/` | scheduled jobs: maintenance, backups, checks, retention, alerts | 12 |
| `mailer/` | e-mail sender and templates (German and English) | 12 |
| `quotes/` | created PDF and Excel quotes (not in Git) | 11 |
| `scripts/` | helper scripts | 1+ |
| `tests/` | automated tests | 1+ |
| `docs/` | architecture, phases, glossary, decisions, data dictionary, runbook, study notes | 1+ |

## Conventions
- **Money** is always `Decimal`, rounded half-up (`ROUND_HALF_UP`) to cents. Never `float`.
- **No hard-coded business values.** Rates, surcharges, VAT and validity live in YAML
  or database tables.
- **The browser never calculates prices.** Only the API returns prices.
- **Loads are idempotent.** Running a load twice gives the same result.
- **No secrets in code.** Passwords live only in `.env`; `.env.example` holds placeholders.
- **Line endings** are LF (CRLF only for `.ps1`, `.bat`, `.cmd`), enforced by `.gitattributes`.
- **Database structure** changes only through new migration files; every table has one
  owner (migrations, dbt seeds or dbt models).
- **Validity periods** include the start day and exclude the end day (`[valid_from, valid_to)`).
- **Code style**: ruff, line length 100. Tests with pytest.
- **Every change** comes with a way to verify it.

## Geography
Postcodes from GeoNames, one centroid per postcode, distance = straight line x detour
factor, tariff zones from the Hamburg depot (zone map) or by distance, island flags.
Details and the zone map picture: [docs/geography.md](docs/geography.md).

| Task | Command |
|---|---|
| Load a downloaded GeoNames file (skips a file already loaded) | `python -m ingestion.loaders.geonames` |
| Rebuild postcodes, areas and test everything | `.\scripts\dbt.ps1 build` |
| Show the zone map (no change) | `python scripts\generate_zone_map.py --check` |
| Regenerate the zone map (only with business approval) | `python scripts\generate_zone_map.py`, then `.\scripts\dbt.ps1 seed --select tariff_zone_map` |
| Distance plausibility report | `python scripts\geo_plausibility_report.py` |
| Zone map picture | `python scripts\plot_zone_map.py` -> `docs/images/zone_map.png` |

**Refreshing the postcodes (quarterly):** download `DE.zip` into a new date folder, load
it, `.\scripts\dbt.ps1 build`, review the warnings (cached distances refresh
automatically), and regenerate the zone map only if the business agrees
(`docs/runbook.md`).

## Synthetic data
The generator writes the company's source files (customers, contracts, price lists,
rates, 8,000 shipments, invoices) with realistic mess, plus the correct answers.
Details: [docs/synthetic_data.md](docs/synthetic_data.md), one page per source in
[docs/sources/](docs/sources/).

| Task | Command |
|---|---|
| Generate everything (about 10 s; database must run) | `python -m data_generator.cli generate` |
| Generate one source | `python -m data_generator.cli generate --source tariffs` |
| Check the files against the expected manifest | `python -m data_generator.cli verify` |
| Accept a deliberate change | `python -m data_generator.cli update-manifest` |

Output: `data/raw/synthetic/` and `data/ground_truth/` (not in Git). Same settings and
same postcode load give byte-identical files.

## Data pipeline
Files -> `bronze` (exactly as received, cell by cell and paragraph by paragraph) ->
located values (`bronze.extracted_*`) -> `silver` (typed, checked, matched, every row
with `dq_status`) -> `ref` (only trusted rows, enforced dbt contracts) -> reconciliation
with the ground truth. Problems go to `ops.review_queue`. Details:
[docs/pipeline.md](docs/pipeline.md), [docs/data_quality.md](docs/data_quality.md),
latest result: [docs/reports/phase-06-reconciliation.md](docs/reports/phase-06-reconciliation.md).

| Task | Command |
|---|---|
| Run everything (about 70 s) | `python scripts\run_pipeline.py` |
| After a change in dbt or a seed | `python scripts\run_pipeline.py --from-step dbt` |
| Load files only / show what would be loaded | `python -m ingestion.cli load` / `... load --dry-run` |
| Run the layout extractors | `python -m ingestion.cli extract` |
| Show the source catalogue | `python -m ingestion.cli sources` |
| Update the review queue | `python scripts\sync_review_queue.py` |
| Compare with the ground truth | `python scripts\reconcile_ground_truth.py` |
| dbt documentation and lineage | `.\scripts\dbt.ps1 docs generate`, then `.\scripts\dbt.ps1 docs serve` |

## Pricing engine
A freight request goes in, priced quote options come out: 16 small steps (measures,
service type, distance and zone, price list, base freight, discount, surcharges, diesel,
toll, VAT, cost, margin, history check, decision) as pure functions on a snapshot of the
reference data valid on the pickup date. Every quote stores its calculation trace and can
be recalculated from it. Rules: [docs/pricing_rules.md](docs/pricing_rules.md); code,
CLI and trace: [docs/pricing_engine.md](docs/pricing_engine.md); cross-check with the
history: [docs/reports/phase-07-crosscheck.md](docs/reports/phase-07-crosscheck.md).

| Task | Command |
|---|---|
| Price a request (JSON file) | `python -m pricing_engine.cli price pricing_engine\examples\request_4711.json` |
| Price and save it | `python -m pricing_engine.cli price <file> --save` |
| Explain a saved quote | `python -m pricing_engine.cli explain Q-2026-000088` |
| Re-price the history and compare | `python scripts\crosscheck_pricing.py` |

## API contract and acceptance tests
The agreement between website and API is in `common/contracts/` (schema version 1.6, changelog in the contract document):
request body, login context, customer answer, analyst view, error answer, with JSON Schemas
in [docs/contracts/](docs/contracts/) and examples in [docs/api_contract.md](docs/api_contract.md).
The acceptance set (`tests/acceptance/`) plays 32 requests, 16 invalid requests and 4 flows
exactly as the website will send them; plan and coverage:
[docs/acceptance/test_plan.md](docs/acceptance/test_plan.md), last result:
[docs/reports/phase-08-acceptance.md](docs/reports/phase-08-acceptance.md); over HTTP: [docs/reports/phase-09-acceptance-http.md](docs/reports/phase-09-acceptance-http.md).

| Task | Command |
|---|---|
| Run the acceptance set | `pytest -m acceptance` |
| Run it with a report | `python -m tests.acceptance.runner --report` |
| Mutation check | `python -m tests.acceptance.mutations --report` |
| Rebuild the expected answers (REFERENCE, HAND) | `python -m tests.acceptance.build_expected --hand` |
| Rebuild the hand-check workbook | `python -m tests.acceptance.build_hand_checks` |
| Export the JSON Schemas | `python -m common.contracts.export` |

## Quote API
The API (`quote_api/`, FastAPI) prices requests, stores quotes and runs their lifecycle
(accept, decline, approve, reject, reprice, expiry). Every endpoint with examples:
[docs/api.md](docs/api.md); protection: [docs/security.md](docs/security.md); try it with
[api_examples.http](api_examples.http) (VS Code REST Client) or `/docs`.

Since phase 11 everything runs behind Caddy at **https://localhost:8443** (the API at
`/api`, Keycloak at `/auth`); first steps in [docs/runbook.md](docs/runbook.md), "Start the
stack" (Keycloak database, certificate, test users).

| Task | Command |
|---|---|
| Keycloak database (once) | `python scripts\create_keycloak_db.py` |
| Start the stack | `docker compose build api web` then `docker compose up -d` |
| Trust the local certificate (once) | `powershell -File scripts\export_caddy_root.ps1`, then runbook "Trust the local certificate" |
| Test users (once, development) | `python scripts\seed_dev_users.py` · `python scripts\keycloak_dev_import.py` |
| Check | <https://localhost:8443/api/ready> · <https://localhost:8443/api/docs> |
| Test database for HTTP tests | `python scripts\create_test_db.py` (then test mode, see runbook) |
| API tests | `pytest -m api` (in-process) · `pytest -m live` (stack on freight_test, real tokens) |
| Acceptance over HTTPS | `python -m tests.acceptance.runner --driver http --base-url https://localhost:8443` |
| Load test | `python -m tests.load.run_load_test` |

Logins: Keycloak (realm `freight`); the API checks the token on every call. New accounts
wait until an administrator links them to a customer (page "Konten"). Quotes can be
downloaded as PDF and Excel once the price is shown.

## Website
`web/` (React + TypeScript, Vite, Mantine): customers request a quote in five steps, see
and accept or decline their quotes; guests use a private link; analysts work the approval
queue. The website only shows what the API returns - it never calculates a price. Plan,
pages and screenshots: [docs/website.md](docs/website.md); colours, type, spacing and the
contrast table: [docs/design.md](docs/design.md). The font (Inter) is served from our own
server, there are no external fonts, maps or trackers.

| Task | Command |
|---|---|
| Open the website (Docker) | `docker compose up -d` -> <https://localhost:8443> |
| Development server | `cd web; npm ci; npm run dev` -> <http://localhost:5173> (login and API from the stack) |
| All website checks | `cd web; npm run check` |
| End-to-end tests | see [docs/runbook.md](docs/runbook.md), "Website" |
| Lighthouse (stack in test mode) | `cd web; npm run lighthouse` (phone profile) or `npm run lighthouse -- --desktop` |

"Anmelden" leads to Keycloak's login page (test users in the runbook); guests request
quotes without an account.

## Data sources and attribution
Postcode data © GeoNames (https://www.geonames.org), licensed under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). Changes: one centroid per postcode and
per postcode area, zones and distances derived. Details: [docs/sources/geonames.md](docs/sources/geonames.md).

The outline of Germany on the website's route map is derived from Natural Earth
(https://www.naturalearthdata.com, public domain): admin 0 countries 1:50m, projected and
simplified by `scripts/make_germany_outline.py`.

## Automation, e-mails and reporting (phase 12)

| Task | Command |
|---|---|
| Everything from scratch | `powershell -File scripts\bootstrap.ps1` |
| Health check and worked example | `powershell -File scripts\smoke_test.ps1` |
| Airflow UI | http://127.0.0.1:8081 (login from `.env`) |
| E-mails (local) | http://127.0.0.1:8025 |
| Build the reporting layer now | `python scripts\run_pipeline.py --only gold` |
| Power BI | [docs/powerbi_guide.md](docs/powerbi_guide.md) (user `report_reader`) |
| Tests | `pytest -m mail`, `pytest -m airflow`, `pytest -m gold`, `pytest tests\jobs` |

Details: [docs/runbook.md](docs/runbook.md) (Airflow, Mailer, Backups, Rotating secrets,
Incidents), [docs/learning/phase-12.md](docs/learning/phase-12.md).
