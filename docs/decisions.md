# Decision log

Short record of the main technical decisions, why they were made and what else was
considered.

| # | Decision | Reason | Alternatives considered |
|---|---|---|---|
| 1 | **Python 3.12** | Mature release with full support in Airflow, dbt, FastAPI and the data libraries used here. | Python 3.13 (newer; some libraries lag behind), 3.11 (older). |
| 2 | **PostgreSQL 16** | Open source, reliable, strong SQL and `NUMERIC` type for exact money values, schema support for the data layers, well supported by dbt. | MySQL (weaker analytics features), SQL Server (licence), SQLite (no concurrent server use). |
| 3 | **dbt Core** | Transformations as version-controlled SQL with tests, documentation and dependency handling. | Plain SQL scripts (no tests or lineage), SQLMesh (smaller community), pandas scripts (logic outside the database). |
| 4 | **Apache Airflow** | Industry standard for scheduling data pipelines, Python-based, good UI and retry handling. | Dagster, Prefect (good, less widespread), Windows Task Scheduler / cron (no dependencies or monitoring). |
| 5 | **FastAPI** | Fast, type-hinted Python API framework with automatic validation and OpenAPI docs. | Django REST Framework (heavier), Flask (more manual work). |
| 6 | **React + TypeScript** | Most widely used front-end library; TypeScript catches errors before runtime. | Vue, Angular, server-rendered HTML templates. |
| 7 | **Keycloak** | Open source identity provider with OpenID Connect, user management and roles, runs in Docker. | Commercial identity services (cost, external dependency), own login code (security risk). |
| 8 | **WeasyPrint / openpyxl** | WeasyPrint turns HTML/CSS templates into PDF; openpyxl writes real `.xlsx` files. Both open source and Python-native. | ReportLab (low-level drawing), XlsxWriter (write-only), LibreOffice conversion (heavy). |
| 9 | **Docker Compose** | One file starts PostgreSQL, Airflow and Keycloak the same way on every machine. | Local installs (version drift), Kubernetes (too complex for one developer). |
| 10 | **Private GitHub repository** | Version history, backup and later CI; private until the project is ready to show. | GitLab, Bitbucket, no remote (no backup). |
