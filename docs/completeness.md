# Completeness check (version 1.0.0, 2026-11-02)

Every planned item - from [phases.md](phases.md), the design decisions in
[decisions.md](decisions.md) and the phase requests - with its status and the evidence.
DONE = built and tested; DEFERRED = consciously left for later (reason given);
NOT DONE = missing (reason given).

## Summary

| Status | Items |
|---|---|
| DONE | 118 |
| DEFERRED | 7 |
| NOT DONE | 0 |

Deferred: Power BI report (built by hand by the owner), guest captcha (owner's decision 119),
legal texts (legal department), real data (next step), road routing with OSRM, hosting,
phone Lighthouse performance >= 90. Details in the tables.

## Phase 1 - Foundation

| Item | Status | Evidence |
|---|---|---|
| Git repository, structure, `.gitignore`, `.gitattributes`, `.editorconfig`, VS Code settings | DONE | repository root; `.vscode/` |
| Python 3.12 venv, pinned requirements, `pyproject.toml` (ruff, pytest markers) | DONE | `requirements*.txt`, `pyproject.toml` |
| `.env.example`, configuration loader, `config/company.yaml` (only place of the company) | DONE | `common/config.py`, `tests/test_config.py` |
| Guards: forbidden words, no secrets (Git hooks, gitleaks) | DONE | `.git/hooks` (local), [security.md](security.md) review 2026-11-02 |
| Environment check script, first tests, docs | DONE | `scripts/check_env.ps1`, `tests/unit` |

## Phase 2 - Database

| Item | Status | Evidence |
|---|---|---|
| PostgreSQL 16.15 in Docker, 127.0.0.1, healthcheck, named volume | DONE | `docker-compose.yml` |
| Seven schemas, group roles, one login user per component | DONE | `sql/migrations/V001-V002`, `scripts/create_db_users.py` |
| Migration runner (applied once, change detection) and migrations V001-V030 | DONE | `scripts/migrate.py`, `sql/migrations/` |
| Data dictionary, data model, ER diagrams | DONE | [data_dictionary.md](data_dictionary.md), [data_model.md](data_model.md), interactive ERD [erd/database_erd.html](erd/database_erd.html) (replaces the static picture of phase 2) |
| Backup, restore test, reset scripts | DONE | `scripts/backup_db.ps1`, `restore_db.ps1`, `reset_db.ps1`; automated in phase 12 |
| Database integration tests incl. overlap check | DONE | `tests/integration` (`pytest -m db`) |

## Phase 3 - Business rules and seeds

| Item | Status | Evidence |
|---|---|---|
| Rules and settings as YAML with validity, ASSUMPTION/CONFIRMED | DONE | `config/business_rules.yaml`, [business_rules.md](business_rules.md) |
| Validated loader with history protection, dry run, load log | DONE | `scripts/load_business_rules.py`, `common/rules_schema.py`, tests |
| dbt project, seeds with tests | DONE | `dbt_project/seeds/`, `_seeds.yml` |
| Guide for changing a rule, open questions | DONE | [how_to_change_a_rule.md](how_to_change_a_rule.md), [open_questions.md](open_questions.md) |

## Phase 4 - Postcodes, zones, distances

| Item | Status | Evidence |
|---|---|---|
| GeoNames loader, located places only (no organisation names) | DONE | `ingestion/loaders/geonames.py`, dbt test `assert_names_only_from_located_places` |
| Postcode models, area centres, depot coverage, islands, exceptions | DONE | `dbt_project/models/ref/` |
| Distance (straight line x detour factor) with cache, zones, zone map | DONE | `pricing_engine/geo.py`, [geography.md](geography.md), `docs/images/zone_map.png`; 20457 -> 80331 = 764 km, zone 7 |
| Road routing (OSRM) | DEFERRED | straight line x detour factor was the plan (decision in phase 4); OSRM is a next step ([handover.md](handover.md)) |

## Phase 5 - Synthetic data

| Item | Status | Evidence |
|---|---|---|
| Generator for 91 source files with planted issues and ground truth | DONE | `data_generator/`, [synthetic_data.md](synthetic_data.md) |
| Byte-identical runs (manifest), independent reference pricer | DONE | `python -m data_generator.cli verify`, `tests/synthetic` |

## Phase 6 - Ingestion and dbt

| Item | Status | Evidence |
|---|---|---|
| Two bronze levels, source catalogue, extractors | DONE | `ingestion/`, `config/sources.yaml` |
| Silver with data quality, customer snapshot (SCD2), ref with contracts, price history | DONE | `dbt_project/models/silver`, `ref`, `snapshots/` |
| Review queue, pipeline command, reconciliation targets met | DONE | `scripts/run_pipeline.py`, [reports/phase-06-reconciliation.md](reports/phase-06-reconciliation.md) |

## Phase 7 - Pricing engine

| Item | Status | Evidence |
|---|---|---|
| 16 steps, Decimal half-up, trace, decision, storage | DONE | `pricing_engine/`, [pricing_rules.md](pricing_rules.md) |
| Worked example 498.12 net / 592.76 gross; 7,825 shipments re-priced, 0 unexplained | DONE | `tests/unit`, [reports/phase-07-crosscheck.md](reports/phase-07-crosscheck.md) |

## Phase 8 - Acceptance tests

| Item | Status | Evidence |
|---|---|---|
| 2027 data, API contract with JSON Schemas | DONE | `common/contracts/`, [api_contract.md](api_contract.md) |
| 32 cases, 16 invalid requests, 4 flows (REFERENCE/HAND/BASELINE), mutation check | DONE | `tests/acceptance`, [acceptance/](acceptance/) |

## Phase 9 - Quote API

| Item | Status | Evidence |
|---|---|---|
| Endpoints, lifecycle, state machine, idempotent replays, outbox, rate limits | DONE | `quote_api/`, [api.md](api.md), `tests/api` |
| Acceptance over HTTP, load test | DONE | [reports/phase-09-acceptance-http.md](reports/phase-09-acceptance-http.md), [reports/phase-09-load-test.md](reports/phase-09-load-test.md) |

## Phase 10 - Website

| Item | Status | Evidence |
|---|---|---|
| Request form, quote pages, guest links, my quotes, analyst pages, DE/EN | DONE | `web/`, [website.md](website.md) |
| Prices only from the API, accessibility (axe), E2E | DONE | `web/e2e`, component tests |

## Phase 11 - Login, documents, HTTPS, design, location field

| Item | Status | Evidence |
|---|---|---|
| Keycloak login, PENDING accounts linked by an admin | DONE | `quote_api/auth.py`, `infra/keycloak/`, E2E `auth.spec.ts` |
| PDF and Excel quotes (de/en), stored with hash | DONE | `quote_api/documents/`, `tests/api` |
| HTTPS through Caddy, security headers, review | DONE | `web/Caddyfile`, [security.md](security.md) |
| Guest captcha | DEFERRED | owner's decision 119 (no captcha; rate limit per IP); revisit before go-live |
| Website design round (tokens, contrast, self-hosted font, map, truck floor, why-this-price) | DONE | [design.md](design.md), decisions 125-131, `docs/images/website/` |
| Lighthouse >= 90 on phones | DEFERRED | desktop 98-100, phone profile 74-84; needs a prerendered start page (open question) |
| "Postcode or city" search field (contract 1.7) | DONE | decision 132, `tests/api/test_locations.py`, E2E `location.spec.ts` |
| Website settings (legal links hidden, fixed time not offered, no VAT in footer) | DONE | decision 133, `web/src/siteConfig.ts` |
| Legal texts (Impressum, Datenschutz, AGB) | DEFERRED | placeholders; texts come from legal; links must be shown before go-live |

## Phase 12 - Automation, e-mails, reporting, setup, handover

| Item (phase 12 request) | Status | Evidence |
|---|---|---|
| 1 Mailpit pinned, SMTP 1025, UI 127.0.0.1:8025 | DONE | `docker-compose.yml` (`axllent/mailpit:v1.31.5`) |
| 1 Mailer container (API image), every 30 s, retries with backoff, FAILED after 5 with last_error, never twice, no personal data in logs | DONE | `mailer/`, `tests/mailer/test_mailer.py` (22 tests), decision 134 |
| 1 Jinja2 templates HTML + text, de/en, company data from config, links from PUBLIC_BASE_URL: request received, quote ready, quote rejected, accepted -> sales with PDF, analyst reminder, morning summary, job failure, yearly price alert | DONE | `mailer/templates/` (8 + layout), template test in both languages |
| 1 Recipients: customer user, guest e-mail, SALES/ANALYST/ADMIN from .env | DONE | `mailer/send.py` (`_recipient`), `.env.example` |
| 1 Keycloak SMTP -> Mailpit, password reset and e-mail verification | DONE | `scripts/keycloak_realm_settings.py`, `realm-freight.json`, E2E `automation.spec.ts` (reset e-mail) |
| 2 Airflow 3.x pinned, LocalExecutor, own database and user, custom image, UI 127.0.0.1:8081, admin from .env, Europe/Berlin, catchup off, max_active_runs 1, retries 2 with backoff, failure -> alert e-mail | DONE | `airflow/Dockerfile`, `docker-compose.yml`, `airflow/dags/freight_common.py`, `tests/airflow` (9 tests), decision 135 |
| 2 DAGs call existing modules/scripts | DONE | `scripts/run_pipeline.py --only`, `jobs/` |
| 2 `reference_data_nightly` (load, extract, dbt silver+ref with tests, build info, review sync, dbt gold with tests, freshness, run summary, morning e-mail; reconciliation only with ground truth) | DONE | `airflow/dags/reference_data_nightly.py`; run once on freight_test: SUCCESS |
| 2 `quote_maintenance` (hourly expiry with events, reminder in office hours) | DONE | `jobs/quote_maintenance.py`, `tests/jobs`, run once on freight_test |
| 2 `database_backup` (03:00, 7 daily + 4 weekly, Sunday restore and row-count compare) | DONE | `jobs/backup.py`; run once; restore check: 86 tables, 0 differences |
| 2 `yearly_price_check` (1 Nov - 1 Dec, coverage, customers without next-year contract) | DONE | `jobs/price_check.py`; run once: 3935, 4800, 5136, 5804 reported |
| 2 `guest_data_retention` (weekly, 365 days, amounts kept, security.md) | DONE | `jobs/retention.py`, [security.md](security.md), `tests/jobs` |
| 2 `postcode_refresh` (manual: download, load, dbt) | DONE | `airflow/dags/postcode_refresh.py`; run once on freight_test: download and load worked, dbt tests stopped the newer file (English state names) - see [handover.md](handover.md) |
| 2 Tests: DAG import (errors, schedules, cycles), each DAG once with `airflow dags test` on freight_test | DONE | `tests/airflow/test_dags.py`; learning notes phase 12 |
| 3 Gold star schema: 7 dimensions with -1 rows, 6 facts as specified | DONE | `dbt_project/models/gold/`, decision 138 |
| 3 KPI views (daily requests, instant share, time to quote p50/p90, approval rate, win rate, margin by lane and service, history deviation, invoice differences) | DONE | `kpi_*.sql` |
| 3 Tests: keys, relationships, not null, accepted values, gold totals = quote totals, no unneeded customer data | DONE | `_gold.yml`, `tests/assert_gold_*.sql` (83 passing), `tests/integration/test_gold.py` (28) |
| 3 Grants: report_reader reads gold only; exposure; data dictionary | DONE | V002 defaults + test, `_exposures.yml`, [data_dictionary.md](data_dictionary.md#schema-gold-reporting) |
| 4 Power BI guide (connect, tables, relationships, date table, 4 pages, refresh, errors), theme.json, measures.dax, SQL check queries | DONE | [powerbi_guide.md](powerbi_guide.md), [powerbi/](powerbi/) (queries checked as report_reader) |
| 4 The Power BI report itself | DEFERRED | built by the owner in Power BI Desktop with the guide (as agreed in the request) |
| 5 `bootstrap.ps1` (tools, .env with random secrets never overwritten, services, migrations, seeds, users, synthetic data, pipeline, gold, web build, smoke test; idempotent) | DONE | `scripts/bootstrap.ps1`, fresh-clone test below |
| 5 `smoke_test.ps1` (health of all services + worked example 592.76 via the API) | DONE | `scripts/smoke_test.ps1`, `scripts/smoke_check.py` |
| 5 Compose: pinned images, healthchecks, restart policies, 127.0.0.1 binds, profiles core/ops | DONE | `docker-compose.yml` |
| 5 Fresh-clone test with separate names, smoke test, removal after asking | DONE | see [Final run](#final-run) |
| 5 Final E2E: worked example -> PDF; case 4 -> approval -> "quote ready" e-mail -> accept -> sales e-mail with PDF; nightly run -> gold; expiry with a fixed clock; password reset e-mail | DONE | `web/e2e/automation.spec.ts` |
| 5 Clean-up: dead code, unused config, TODOs, pinned versions, pip-audit, npm audit, gitleaks | DONE | 4 unused functions removed, placeholder READMEs replaced, broken ERD picture link replaced, 0 TODOs; scans in [security.md](security.md) |
| 7 architecture, runbook, handover, presentation, learning index, CHANGELOG, README | DONE | [architecture.md](architecture.md), [runbook.md](runbook.md), [handover.md](handover.md), [presentation.md](presentation.md), [learning/index.md](learning/index.md), `CHANGELOG.md`, `README.md` |
| Real data onboarding | DEFERRED | the platform runs on synthetic data by design; plan in [handover.md](handover.md) |
| Hosting (server, domain, certificate, mail server, off-site backups) | DEFERRED | local platform by design; next step in [handover.md](handover.md) |

## Design decisions

All 140 decisions in [decisions.md](decisions.md) are implemented as recorded; later
decisions that replaced earlier ones say so in their text (e.g. 90 replaces 77 for scope
ALL, 119 removes the captcha of the phase 11 plan). Decisions that leave something open
point to [open_questions.md](open_questions.md).

## Final run

One complete run on 2026-11-03, after all changes of phase 12 (stack in test mode for the
HTTP tests, then back in normal mode):

| Check | Result |
|---|---|
| `npm run check` (types, lint, format, component tests, build, size) | 354 component tests passed; first page 249 KB JavaScript gzip (budget 300 KB) |
| E2E, all specs (`npm run e2e`) | 31 passed, including the 5 of `automation.spec.ts` |
| pytest, all markers | 675 passed, 1 skipped (a location example that is not in the GeoNames data) |
| ruff check and format | clean |
| Pipeline with dbt build (`scripts/run_pipeline.py`) | SUCCESS: dbt 459 pass + 2 known warnings, gold 83 pass, freshness OK, reconciliation all targets met (reference data 2,979 of 2,979 rows) |
| Acceptance set | 52 of 52 in each mode: engine, HTTP in-process, HTTP against the container |
| DAGs | 6 DAGs import without errors (`pytest -m airflow`); every DAG ran once with `airflow dags test` on freight_test |
| Smoke test (`scripts/smoke_test.ps1`) | PASSED, worked example 592.76 EUR |
| Fresh clone (`bootstrap.ps1 -Instance freightclone -PortShift 1000`) | READY in one run, smoke test PASSED; stack, volumes and folder removed afterwards |
| Scans | forbidden words: none; company name only in `config/company.yaml`; gitleaks: no leaks (760 files and the history) |

What the fresh-clone run and the first full run found and fixed (details in
[learning/phase-12.md](learning/phase-12.md), step 5): a host port held by another program
(bootstrap now checks ports first), container names written in two scripts (now from
`STACK_NAME`), a fixed token issuer in the API (now from `KEYCLOAK_HOSTNAME`), toll rates of
two years compared under one key in the reconciliation, and Airflow's scheduled runs
overlapping with test runs (test mode sets `AIRFLOW_USE_JOB_SCHEDULE=false`).
