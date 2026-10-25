# Architecture

## Components
| Component | Technology | Responsibility |
|---|---|---|
| Database | PostgreSQL 16 | Stores raw data, cleaned data, reference data, quotes, app data, reporting tables and run logs |
| Ingestion | Python | Loads source files unchanged into `bronze`; idempotent |
| Transformations | dbt Core | Builds `silver`, `ref` and `gold` from `bronze` with tested SQL models |
| Scheduling | Apache Airflow | Runs ingestion, dbt and reporting jobs on a schedule |
| Pricing engine | Python package | Calculates a price from a request and the `ref` data; `Decimal`, half-up to cents |
| Quote API | FastAPI | Validates requests, calls the pricing engine, stores quotes, serves PDF/Excel |
| Website | React + TypeScript | Request form and quote display; never calculates prices |
| Login | Keycloak | User accounts and tokens (OpenID Connect) for website and API |
| Documents | WeasyPrint, openpyxl | PDF and Excel quote files |
| Reporting | Power BI Desktop | Dashboards on the `gold` schema |
| Configuration | `.env`, `config/*.yaml` | Secrets and machine settings; company and business settings |

## Data flow
1. **Sources**: postcode lists, distance data, tariffs and synthetic customer and
   shipment data arrive as files in `data/raw/`.
2. **bronze**: Python loaders copy them unchanged into `bronze` tables, with load
   time and source file name.
3. **silver**: dbt cleans, types and de-duplicates the data.
4. **ref**: dbt builds the reference data the pricing engine needs (postcodes, zones,
   distances, rate cards, surcharges).
5. **Pricing engine**: reads `ref` and calculates the price for a request.
6. **Quote API**: receives the request from the website, calls the engine and stores
   request and quote in the `quote` schema.
7. **Website / PDF / Excel**: shows the quote and offers the documents.
8. **gold**: dbt builds reporting tables from quotes and shipments.
9. **Reporting**: Power BI reads `gold`.

## Database schemas
| Schema | Content | Written by |
|---|---|---|
| `bronze` | Raw data exactly as loaded, plus load metadata | ingestion |
| `silver` | Cleaned, typed, de-duplicated data | dbt |
| `ref` | Reference data: postcodes, zones, distances, rate cards, surcharges, business rules | dbt / seeds |
| `quote` | Freight requests, quotes and quote lines | quote API |
| `app` | Application data such as customer accounts and settings | quote API |
| `gold` | Reporting tables (facts and dimensions) | dbt |
| `ops` | Pipeline runs, load audit and data quality results | ingestion, Airflow, dbt |

## Diagram
```mermaid
flowchart LR
    SRC[Source files<br/>data/raw] --> ING[Ingestion<br/>Python]
    ING --> BR[(bronze)]
    BR --> DBT1[dbt]
    DBT1 --> SI[(silver)]
    SI --> DBT2[dbt]
    DBT2 --> REF[(ref)]
    REF --> PE[Pricing engine<br/>Python]
    WEB[Website<br/>React + TS] -->|request| API[Quote API<br/>FastAPI]
    API --> PE
    PE -->|price| API
    API -->|quote| WEB
    API --> Q[(quote / app)]
    API --> DOC[PDF / Excel]
    Q --> DBT3[dbt]
    DBT3 --> GO[(gold)]
    GO --> BI[Power BI]
    KC[Keycloak] -.login.-> WEB
    KC -.token check.-> API
    AF[Airflow] -.schedules.-> ING
    AF -.schedules.-> DBT1
    ING -.run log.-> OPS[(ops)]
```

## Principles
- One source of truth per value: secrets in `.env`, settings in YAML, business data in tables.
- Prices are calculated only on the server, by the pricing engine.
- Every load and transformation can be re-run safely (idempotent).
- Money is `Decimal`, rounded half-up to cents, at every step that produces an amount.
