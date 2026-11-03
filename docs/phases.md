# Phases

The project is built in 12 phases. Each phase ends with working, tested results and
updated documentation, including study notes in `docs/learning/`.

## Phase 1: Project foundation
- **Goal:** a clean, reproducible project setup.
- **Deliverables:** Git repository, folder structure, Python 3.12 virtual environment,
  pinned requirements, `pyproject.toml`, `.env.example`, `config/company.yaml`,
  configuration loader, `.gitignore`, `.gitattributes`, `.editorconfig`, VS Code
  settings, documentation, first tests, environment check script.
- **Done when:** `ruff check .` and `pytest` pass, no secrets or local files are
  tracked, and the repository is pushed to GitHub.

## Phase 2: Database
- **Goal:** PostgreSQL running locally in Docker with all schemas, roles and the
  migration-owned tables.
- **Deliverables:** `docker-compose.yml`; data dictionary and ER diagrams; migration
  runner `scripts/migrate.py` with migrations `sql/migrations/V001`-`V008` (extensions,
  the schemas `bronze`, `silver`, `ref`, `quote`, `app`, `gold`, `ops`, group roles and
  privileges, ops/bronze/ref settings/app/quote tables, indexes); login users via
  `scripts/create_db_users.py`; database integration tests; backup, restore-test and
  reset scripts; runbook.
- **Done when:** `docker compose up -d` starts a healthy database, `migrate.py` applies
  all migrations exactly once, `pytest -m db` passes, and a backup restores with
  identical row counts. ✅ done

## Phase 3: Business rules and seeds
- **Goal:** all business rules and reference lists stored as data, not code, with
  history and a visible status (assumption or confirmed).
- **Deliverables:** migrations V009 (rule tables, status, `ref.v_rules_current`) and
  V010 (repeatable config loads); `config/business_rules.yaml`, `company.yaml`,
  `quote_terms.yaml`; Pydantic validation (`common/rules_schema.py`); loader
  `scripts/load_business_rules.py` (diff, dry run, history protection, one transaction,
  load log); dbt project with seeds `charge_type`, `charge_alias`, `packaging_type`,
  `packaging_alias`, `service_level` and dbt tests; unit and database tests; documents
  `business_rules.md`, `how_to_change_a_rule.md`, `open_questions.md`.
  Prices themselves (tariffs, diesel floater, toll) follow in phase 6.
- **Done when:** the rules load idempotently, changes to versions in use are refused,
  `pytest`, `dbt test` and ruff pass. ✅ done

## Phase 4: Postcodes, zones, distances
- **Goal:** every German postcode located, distances between postcodes and the tariff
  zone of every shipment available.
- **Deliverables:** GeoNames download and loader into `bronze.raw_postal_code`; first dbt
  models (`silver.postal_code_place`, `ref.postal_code`, `ref.plz_area_centroid`,
  `ref.depot_coverage`); seeds `depot`, `depot_catchment`, `island_postcode`,
  `tariff_zone_map` (generated); rules `DETOUR_FACTOR`, `MIN_DISTANCE_KM`, zone bands
  (V011); `pricing_engine/geo.py` (normalize, lookup with fallback, distance with cache,
  zone by the relation rule); tests, plausibility report, zone map picture,
  `docs/geography.md`.
- **Done when:** any pair of valid postcodes returns a distance and a zone (20457 ->
  80331 = 764 km, zone 7), `pytest` and `dbt build` pass. ✅ done

## Phase 5: Synthetic data
- **Goal:** realistic test data without real customer information.
- **Deliverables:** `data_generator/` with one module per source and a command line
  (`generate`, `verify`, `update-manifest`); 91 source files in `data/raw/synthetic/`
  (customers, 40 contracts, 7 price lists, FTL/part load, surcharges, diesel, toll, costs,
  24 monthly shipment files, 12 invoice files) with planted issues; ground truth in
  `data/ground_truth/`; independent reference pricer; expected manifest; tests;
  `docs/synthetic_data.md` and `docs/sources/`.
- **Done when:** the generator produces byte-identical files on every run with the same
  seed (manifest), the worked example gives 498.12 EUR net and the history check
  13.90 / 14.60 / 15.40 (WITHIN), every planted issue is logged, `pytest` and
  `dbt build` pass. ✅ done

## Phase 6: Ingestion and dbt
- **Goal:** automated path from files to clean reference data.
- **Deliverables:** two bronze levels (raw rows, cells and paragraphs; located values with
  lineage and confidence; V014-V016); source catalogue `config/sources.yaml` with layouts;
  load framework and layout extractors (`ingestion/`); dbt macros, 24 silver models with
  `dq_status` / `dq_reasons`, customer snapshot (SCD2), 17 ref models with enforced
  contracts, price history; review queue sync; pipeline command; reconciliation with the
  ground truth; `docs/pipeline.md`, `docs/data_quality.md`, report
  `docs/reports/phase-06-reconciliation.md`.
- **Done when:** the pipeline runs twice with identical results, all tests pass, and the
  reconciliation meets its targets (reference data 100 %, shipments >= 99.5 %, planted
  issues >= 95 % per type, false alarms <= 0.5 %, 4711 history row 13.90 / 14.60 / 15.40).
  ✅ done

## Phase 7: Pricing engine
- **Goal:** correct, explainable prices.
- **Deliverables:** Python package that computes chargeable weight, base rate,
  surcharges, margin and VAT with `Decimal` and returns a line-by-line breakdown.
- **Done when:** unit tests cover every rule and rounding is half-up to cents.
- **Status:** done. `pricing_engine/` (16 steps in one module per area, reference snapshot,
  engine with options and calculation trace, store, CLI), rules in
  [pricing_rules.md](pricing_rules.md), design in [pricing_engine.md](pricing_engine.md);
  13 new rules (V018 allows 0), seed `vehicle_toll_class`, list-equivalent history
  columns, V019 for quote storage. Worked example 498.12 net / 592.76 gross / SHOWN equals
  the ground truth; cross-check of 7,825 historical shipments: 0 unexplained differences
  ([report](reports/phase-07-crosscheck.md)), kept as a regression test with an allowlist
  of 177 shipments; rejected requests stored (V020); decisions 72-82.

## Phase 8: Test requests
- **Goal:** proof that the engine calculates as a pricing expert would.
- **Deliverables:** hand-checked reference cases in `ground_truth/` and a test that
  compares engine results against them.
- **Done when:** all reference cases match to the cent.
- **Status:** done. (A) 2027 reference data through the generator (yearly price update
  practised: 41 files loaded, 10 as version 2; 4 customers without 2027 contract); (B) the
  request/response contract `common/contracts` with JSON Schemas and `docs/api_contract.md`;
  (C) acceptance set: 32 cases, 16 invalid requests, 4 flows, expected answers REFERENCE /
  HAND / BASELINE, runner with EngineDriver (HttpDriver for phase 9), mutation check
  (5 of 5 caught); decisions 83-89. Review 2026-10-28: history of all customers in
  standard-list terms (decision 90), groupage history bands = price brackets from 500 kg
  (rule `HIST_2026B`, decision 91), re-delivered files replace only the periods they
  contain (decision 92, 9 dbt scenario tests).

## Phase 9: Quote API
- **Goal:** prices available over HTTP.
- **Deliverables:** FastAPI endpoints to submit a request and get or list quotes,
  request validation, storage in the `quote` schema, OpenAPI documentation, API tests.
- **Done when:** a request sent to the API returns a stored, correctly priced quote.
- **Status:** done. `quote_api/` (FastAPI, sync endpoints, pool of `api_user`): 19 endpoints
  under `/api/v1` plus `/health` and `/ready`; development login `X-Dev-User` (dev only);
  lifecycle with state machine (service + database trigger), transactional e-mail outbox,
  idempotent submissions with stored answers, rate limits, JSON logs without personal
  data, security headers, Docker image and compose service; migrations V021-V025; test
  database `freight_test`. Acceptance 52/52 with EngineDriver, HTTP in-process and HTTP
  against the container; load test p95 submit 68 ms, 0 errors ([api.md](api.md),
  [security.md](security.md), decisions 93-103).

## Phase 10: Website
- **Goal:** customers can request a quote in the browser.
- **Deliverables:** React + TypeScript app with request form, validation messages and
  quote display; prices come only from the API.
- **Done when:** a request entered on the website shows the same price as the API.
- **Status:** done. `web/` (Vite, React 19, TypeScript strict, Mantine 9, TanStack Query,
  React Hook Form + Zod, i18next DE/EN): request form in 5 steps, quote page for customers
  and guests, my quotes, analyst queue and quote page, legal pages; Docker service `web`
  (Caddy) on 127.0.0.1:8080. API additions with contract 1.2 (company, terms, pickup
  dates, me, original request, chargeable-weight text, queue waiting hours). 31 component
  tests, 15 E2E tests with axe on every page (worked example 592,76 / 738,06 / 616,56 €);
  first page 180 KB JavaScript gzip. Decisions 105-116, [website.md](website.md).

## Phase 11: Login, downloads, security
- **Goal:** secure access and quote documents.
- **Deliverables:** Keycloak login for website and API, PDF (WeasyPrint) and Excel
  (openpyxl) quote downloads, security headers, input limits, secret handling review.
- **Done when:** only logged-in users can request quotes and download their own PDF
  and Excel files.
- **Status:** done. Keycloak 26.8.0 behind Caddy (`/auth`, own database, realm import,
  PKCE, 5-minute tokens, brute-force protection, password policy; test users only through
  `scripts/keycloak_dev_import.py`); API checks tokens (PyJWT, JWKS), accounts PENDING until
  an administrator links the customer (admin page "Konten"); `X-Dev-User` removed; no guest
  captcha (owner's decision 119). PDF (WeasyPrint, in the container) and Excel (openpyxl,
  formulas) in German and English, stored with hash, regenerated per version; HTTPS on
  https://localhost:8443 as single entry (HTTP redirects, HSTS, strict CSP, forwarded IP
  only from Caddy); migrations V026-V027; contract 1.4; security review (gitleaks, pip-audit,
  npm audit). Decisions 118-122.

## Phase 12: Automation, email, reporting
- **Goal:** the platform runs on its own and is measurable.
- **Deliverables:** Airflow DAGs for ingestion and dbt, quote emails, `gold` reporting
  models, Power BI report.
- **Done when:** the pipelines run on schedule, quotes are emailed, and the Power BI
  report shows current figures from `gold`.
- **Status:** done (2026-11-02). Mailpit and a mailer container send the outbox (8
  templates, de/en, retries, PDF for sales); Keycloak password reset and e-mail
  verification; Airflow 3.3.2 with six DAGs (nightly build with gold and morning summary,
  quote maintenance, backups with restore check, yearly price check, guest data retention,
  postcode refresh); gold star schema (7 dimensions, 6 facts, 7 KPI views) with tests,
  `report_reader` reads gold only; Power BI guide, measures, theme and check queries (the
  report itself is built by hand); one-command setup and smoke test; fresh-clone test;
  handover documents. Migrations V029-V030, decisions 134-140,
  [completeness.md](completeness.md).
