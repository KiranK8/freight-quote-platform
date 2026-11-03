# Architecture

A freight quote platform for German domestic road freight: customers and guests request
a price on a website and get it in seconds; analysts check the unusual ones; management
sees the results in Power BI. Everything runs locally in Docker; one command sets it up
(`scripts\bootstrap.ps1`).

## Two data products

| Product | Schema | Built by | Used by | Purpose |
|---|---|---|---|---|
| **Pricing reference data** | `ref` | dbt from `silver` (sources) + config loader + seeds | pricing engine, quote API | the rules and prices a quote is calculated with - correct today |
| **Reporting layer** | `gold` | dbt from `quote`, `ops`, `silver` | Power BI (`report_reader`) | what happened: requests, quotes, margins, speed, invoices - a star schema |

Both are rebuilt every night by `reference_data_nightly` with their tests; a failing test
stops the run and alerts the admin.

## Components

| Component | Technology (pinned) | Container | Responsibility |
|---|---|---|---|
| Database | PostgreSQL 16.15 | `freight-db` | All data in 7 schemas; also Keycloak's and Airflow's own databases |
| Ingestion | Python (`ingestion/`) | (jobs) | Source files unchanged into `bronze`; idempotent (file hash) |
| Transformations | dbt Core 1.12 | (jobs) | `silver`, `ref`, `gold` with tests, contracts, a customer snapshot (SCD2) |
| Pricing engine | Python (`pricing_engine/`) | inside the API | 16 steps from request to price; `Decimal`, half-up to cents; trace of every step |
| Quote API | FastAPI 0.162 | `freight-api` | Validates, prices, stores, lifecycle (accept, approve, expire), documents, outbox |
| Mailer | Python (`mailer/`) | `freight-mailer` | Sends the e-mail orders of `ops.email_outbox` (retries, never twice) |
| Mail catcher | Mailpit 1.31.5 | `freight-mailpit` | Receives every e-mail locally (UI 127.0.0.1:8025); replaced by a real server later |
| Website | React 19 + TypeScript, Vite | `freight-web` | Request form, quotes, analyst and admin pages; never calculates prices |
| Entry / HTTPS | Caddy 2.10 | `freight-web` | https://localhost:8443: website, `/api` -> API, `/auth` -> Keycloak |
| Login | Keycloak 26.8 | `freight-keycloak` | Accounts, tokens (OpenID Connect), password reset and e-mail verification |
| Scheduling | Airflow 3.3.2 (LocalExecutor) | `freight-airflow-*` | Six DAGs; tasks run the project's own code |
| Reporting | Power BI Desktop | (Windows) | Report on `gold` ([powerbi_guide.md](powerbi_guide.md)) |

## Containers and profiles

```mermaid
flowchart TB
    subgraph host["This computer (127.0.0.1 only)"]
        B[Browser] -->|https :8443| CADDY
        PBI[Power BI Desktop] -->|:5432 report_reader| DB
        ADMIN[Admin browser] -->|:8081| AFAPI
        ADMIN -->|:8025| MP
    end
    subgraph core["profile core"]
        CADDY[web - Caddy + website] -->|/api| API[api - FastAPI + engine]
        CADDY -->|/auth| KC[keycloak]
        API --> DB[(db - PostgreSQL)]
        KC --> DB
        MAILER[mailer] --> DB
        MAILER -->|SMTP 1025| MP[mailpit]
        KC -->|SMTP| MP
    end
    subgraph ops["profile ops"]
        AFAPI[airflow-apiserver] --> DB
        AFS[airflow-scheduler] --> DB
        AFD[airflow-dag-processor] --> DB
        AFS -->|runs jobs| JOBS[project code: ingestion, dbt, jobs]
        JOBS --> DB
    end
```

## Data flow

```mermaid
flowchart LR
    SRC[Source files<br/>data/raw] --> ING[Ingestion]
    GEO[GeoNames<br/>postcodes] --> ING
    CFG[config/*.yaml<br/>rules, company] --> LOAD[Config loader]
    ING --> BR[(bronze)]
    BR --> SI[(silver)]
    SI --> REF[(ref)]
    LOAD --> REF
    SEEDS[dbt seeds] --> REF
    REF --> PE[Pricing engine]
    WEB[Website] -->|request| API[Quote API]
    API --> PE
    PE -->|price, trace| API
    API --> Q[(quote / app)]
    API --> OUT[(ops.email_outbox)]
    OUT --> MAILER[Mailer] --> MAIL[E-mails]
    API --> DOC[PDF / Excel]
    Q --> GO[(gold)]
    SI --> GO
    OPS[(ops: runs, reviews)] --> GO
    GO --> BI[Power BI]
```

1. **Sources** (synthetic company files, GeoNames, YAML rules) arrive in `data/raw/` and
   `config/`.
2. **bronze**: loaded unchanged, cell by cell, with file hash and load id.
3. **silver**: typed, checked, matched (customer names, file versions), every row with a
   data-quality status; problems go to `ops.review_queue`.
4. **ref**: only trusted rows, enforced dbt contracts; `ref.build_info` gets a new id so
   the API refreshes its cached snapshot.
5. **Pricing**: the API validates the request and the engine prices it (zone, chargeable
   weight, tariff or contract, surcharges, history check, margin, decision).
6. **quote**: request, options, lines, events; quotes outside the rules wait for an analyst.
7. **E-mails**: written as orders in the same transaction, sent by the mailer.
8. **gold**: the star schema for reporting, rebuilt nightly.

## Scheduled jobs (Airflow)

| DAG | When | What |
|---|---|---|
| `reference_data_nightly` | 02:00 | load, extract, dbt silver+ref (tests), build id, review queue, dbt gold (tests), freshness, reconciliation (if ground truth), run summary, morning e-mail |
| `quote_maintenance` | hourly | expire quotes; remind analysts of approvals over the review target |
| `database_backup` | 03:00 | dumps of `freight` and `keycloak` (7 daily, 4 weekly); Sunday restore check |
| `yearly_price_check` | daily in November | next year's prices and contracts complete? alert if not |
| `guest_data_retention` | Mondays | anonymise guest contact data after 365 days (not accepted) |
| `postcode_refresh` | by hand | download and load GeoNames, rebuild postcodes |

## Database schemas

| Schema | Content | Written by | Read by |
|---|---|---|---|
| `bronze` | raw data exactly as loaded, plus load metadata | ingestion (`ingest_writer`) | dbt |
| `silver` | cleaned, typed, matched data with quality status | dbt (`dbt_runner`) | dbt |
| `ref` | postcodes, zones, distances, prices, rules, seeds | dbt, config loader | API, engine |
| `quote` | requests, quotes, lines, events, documents | API (`api_user`) | dbt (gold) |
| `app` | website users and their customer link | API | dbt (few columns) |
| `gold` | star schema and KPI views | dbt | Power BI (`report_reader`) |
| `ops` | load log, run summary, review queue, e-mail outbox | all components | jobs, gold |

## Security in short
Details: [security.md](security.md).
- Everything listens on 127.0.0.1; Caddy is the single entry (HTTPS); the API has no port.
- One database user per component with least privilege; `report_reader` reads gold only.
- Tokens from Keycloak; roles and customer link from the API's own account table.
- No secrets in Git (`.env`, generated by bootstrap); no personal data in logs or gold.
- Guest contact data is anonymised after 365 days; backups contain everything and stay local.

## Principles
- One source of truth per value: secrets in `.env`, settings in YAML, business data in tables.
- Prices are calculated only on the server, by the pricing engine; the browser shows them.
- Every load, transformation and job can run again safely (idempotent).
- Money is `Decimal`, rounded half-up to cents, at every step that produces an amount.
- Logic lives in tested Python and SQL; Airflow and the website only orchestrate and show.
