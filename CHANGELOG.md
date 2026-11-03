# Changelog

All notable changes, one entry per phase. Versions follow semantic versioning; the API
contract has its own version history in [docs/api_contract.md](docs/api_contract.md).

## [1.0.0] - 2026-11-02

First complete version: freight quotes for German domestic road freight, from source
files to the website, e-mails, scheduled jobs and reporting.

### Phase 12 - Automation, e-mails, reporting, handover
- E-mails: Mailpit (local mail catcher), mailer container sending `ops.email_outbox`
  (8 templates in German and English, retries with backoff, never twice, PDF for sales);
  Keycloak password reset and e-mail verification (migrations V029, V030).
- Airflow 3.3.2 (LocalExecutor, own database): six DAGs - nightly reference and reporting
  build, hourly quote maintenance, daily backups with Sunday restore check, yearly price
  check, guest data retention, postcode refresh; failure e-mails.
- Gold star schema (7 dimensions, 6 facts, 7 KPI views) with tests; `report_reader` reads
  gold only; Power BI guide, theme, measures and check queries.
- One-command setup (`scripts/bootstrap.ps1`), smoke test, configurable stack names and
  ports, compose profiles `core` and `ops`.
- Handover: architecture, runbook, handover, presentation, completeness check.
- Fixed by the fresh-clone test: port check before start, container names and token issuer
  from the settings, toll rates of both years in the reconciliation, no scheduled Airflow
  runs in test mode.

### Phase 11 - Login, documents, HTTPS, website design
- Keycloak 26.8 login, accounts linked to customers by an admin, PDF and Excel quotes,
  Caddy as the single HTTPS entry, security review.
- Website design system (tokens, contrast-checked colours, self-hosted font), route map,
  truck floor, "why this price", analyst KPIs; "Postcode or city" search field; API
  contract 1.4 - 1.7.

### Phase 10 - Website
- React + TypeScript customer and analyst website (request form, quotes, guest links,
  approval queue), German and English, accessibility checks, end-to-end tests.

### Phase 9 - Quote API
- FastAPI service: submit, lifecycle (accept, decline, approve, reject, reprice, expire),
  idempotent replays, transactional e-mail outbox, rate limits, acceptance tests over HTTP.

### Phase 8 - Acceptance tests
- 2027 price data, the API contract (schema 1.0), 32 acceptance cases, 16 invalid
  requests, 4 flows with reference, hand-checked and baseline values.

### Phase 7 - Pricing engine
- 16-step engine (zones, chargeable weight, tariffs and contracts, surcharges, history
  check, margin, decision), quote storage with a full calculation trace.

### Phase 6 - Ingestion and dbt
- Loaders into bronze, layout extractors, silver with data-quality status, ref with
  contracts, review queue, reconciliation with the ground truth.

### Phase 5 - Synthetic data
- Generator for 91 realistic source files with planted problems and the correct answers.

### Phase 4 - Postcodes, zones, distances
- GeoNames postcodes, area centres, distances with detour factor and cache, zone map.

### Phase 3 - Business rules and seeds
- Rules and settings as data (YAML loader with history protection), dbt seeds.

### Phase 2 - Database
- PostgreSQL 16 with seven schemas, roles per component, migrations, backup and restore.

### Phase 1 - Foundation
- Repository, Python 3.12 environment, configuration loader, first tests, guards against
  committing secrets.
