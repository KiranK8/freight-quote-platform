# Learning notes: index

One page per phase: what was built, why, the commands, what went wrong and 10 questions to
check your understanding. Read them in order; each phase builds on the one before.

| Phase | What it built | Notes | Start with these questions |
|---|---|---|---|
| 1 Foundation | repository, Python environment, configuration loader, Git guards | [phase-01](phase-01.md) | `.gitignore` vs `.git/info/exclude`? What does a pre-commit hook do? |
| 2 Database | PostgreSQL in Docker, 7 schemas, roles, migrations, backup and restore | [phase-02](phase-02.md) | Why only `127.0.0.1`? `down` vs `down -v`? Why never edit an applied migration? |
| 3 Business rules | rules and settings as data with validity periods, dbt seeds | [phase-03](phase-03.md) | Why no business values in code? What does `[valid_from, valid_to)` mean? |
| 4 Geography | GeoNames postcodes, distances, zones, zone map | [phase-04](phase-04.md) | Why zones? Calculate 20457 -> 80331 (764 km, zone 7). |
| 5 Synthetic data | 91 realistic source files with planted problems and the correct answers | [phase-05](phase-05.md) | Why messy files? What does the manifest prove? |
| 6 Ingestion and dbt | bronze, extractors, silver with data quality, ref, review queue, reconciliation | [phase-06](phase-06.md) | Name the five pipeline steps. Why is bronze never changed? |
| 7 Pricing engine | 16 steps from request to price, trace, decision, storage | [phase-07](phase-07.md) | Why is the price date the pickup date? Why no database inside the steps? |
| 8 Acceptance tests | 2027 data, API contract, 32 cases, 16 invalid requests, 4 flows | [phase-08](phase-08.md) | Acceptance test vs scenario test? Why is the customer never in the body? |
| 9 Quote API | FastAPI service, lifecycle, outbox, rate limits, tests over HTTP | [phase-09](phase-09.md) | 401 vs 403 vs 404? What is an idempotent replay? |
| 10 Website | React + TypeScript request form, quotes, analyst pages | [phase-10](phase-10.md) | Why does the website never add up prices? Dates in other time zones? |
| 11 Login, documents, security, design | Keycloak, PDF/Excel, HTTPS, design system, location search | [phase-11](phase-11.md) | Authentication vs authorisation? Why one entry through Caddy? |
| 12 Automation, e-mails, reporting | Mailpit and mailer, Airflow, gold star schema, Power BI guide, one-command setup | [phase-12](phase-12.md) | Why an outbox? Why a star schema with -1 rows? |

## Reading paths

- **How a price is made:** phases 3 -> 4 -> 7 -> [pricing_rules.md](../pricing_rules.md)
- **How data gets in:** phases 5 -> 6 -> [pipeline.md](../pipeline.md)
- **How a customer gets a quote:** phases 8 -> 9 -> 10 -> 11 -> [api.md](../api.md)
- **How it runs by itself and is reported:** phase 12 -> [runbook.md](../runbook.md) ->
  [powerbi_guide.md](../powerbi_guide.md)

## Glossary
Every term the notes use is also in [glossary.md](../glossary.md).
