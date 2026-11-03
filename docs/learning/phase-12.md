# Phase 12: automation, e-mails, reporting and handover

What this phase adds: e-mails that are really sent, scheduled jobs (Airflow), a reporting
layer (gold star schema) for Power BI, a one-command setup, final checks and the handover
documents. Decisions 134-140 in [decisions.md](../decisions.md).

## New terms

- **SMTP**: the protocol e-mail programs use to hand an e-mail to a mail server.
- **Mailpit**: a mail server for development. It accepts every e-mail but never delivers
  it; instead it shows it in a web page (http://127.0.0.1:8025) and through an API, so tests
  can check that an e-mail "arrived".
- **Transactional outbox**: the API does not send e-mails itself. It writes an "order" row
  into `ops.email_outbox` in the same database transaction as the change (quote approved,
  accepted, ...). If the change is rolled back, the order disappears too; if it is
  committed, a separate sender is guaranteed to find the order.
- **Backoff**: after a failed attempt, wait longer before the next one (1, 2, 4, 8 minutes),
  so a mail server that is down is not flooded.
- **`FOR UPDATE SKIP LOCKED`**: a row lock that other readers skip instead of waiting for.
  Two mailers running at the same time therefore never pick the same e-mail.
- **Jinja2 template**: a text with placeholders (`{{ quote_no }}`) and simple logic
  (`{% if lang == "en" %}`) that is filled with values to give the final e-mail.

## Step 1: e-mails

**What and why.** Since phase 9 the API writes e-mail orders but nothing sent them. Now:

1. Migration **V029** extends `ops.email_outbox`: four more templates (analyst reminder,
   morning summary, job failure, yearly price alert), the team recipients ANALYST and ADMIN,
   and `next_attempt_at` for retries. `quote.rfq.language` remembers the page language of
   the requester, so the e-mail comes in German or English.
2. **Mailpit** runs as a container (`axllent/mailpit:v1.31.5`, pinned).
3. The **mailer** (`mailer/`) runs in its own container from the API image
   (`python -m mailer`). Every 30 seconds it takes the due orders one by one, renders the
   template (`mailer/templates/*.j2`, HTML + text, de/en, company data from
   `ref.company_profile` = `config/company.yaml`), sends it and marks it SENT. The sales
   e-mail gets the quote PDF from the document store (the same file the customer
   downloads). Errors: up to 5 attempts with backoff, then FAILED with the error text;
   e-mail addresses are replaced by `<address>` in errors and never logged.
4. **Keycloak** sends its e-mails (password reset, e-mail verification) through Mailpit:
   `scripts/keycloak_realm_settings.py` sets the realm's SMTP server and switches both on.

**Verify.**
```powershell
pytest -m mail                               # 22 tests: templates, retries, no double sending
docker compose ps                            # freight-mailpit and freight-mailer healthy
# open http://127.0.0.1:8025 and send a request on the website: "Ihre Frachtanfrage ..." arrives
```

**What could go wrong.**
- The mailer container is "unhealthy": it touches `/tmp/mailer-heartbeat` after every
  round; if the database is down it logs "database not reachable" and tries again.
- An order stays PENDING: look at `attempts`, `last_error` and `next_attempt_at` in
  `ops.email_outbox` (runbook, "Mailer").
- A real mail server later: set `SMTP_HOST`/`SMTP_PORT` in `.env` and restart the mailer.

## Step 2: Airflow (scheduled jobs)

**New terms.**
- **Airflow**: a scheduler for data jobs. A **DAG** (directed acyclic graph) is one job
  plan: tasks and their order ("load, then extract, then dbt ..."), plus a schedule.
- **LocalExecutor**: Airflow runs the tasks as processes on the same machine; no extra
  queue servers (Celery, Redis) are needed for our small volume.
- **catchup off**: when Airflow starts after a pause, it runs only the most recent missed
  slot, not every missed night.
- **retries with backoff**: a failed task is tried again (2 times), waiting longer each time.

**What and why.**
1. Airflow 3.3.2 runs in four containers of one image (`airflow/Dockerfile`): `airflow-init`
   (prepares Airflow's own database "airflow", made by `scripts/create_airflow_db.py`),
   `airflow-apiserver` (UI on http://127.0.0.1:8081), `airflow-scheduler`,
   `airflow-dag-processor`. They belong to the compose profile `ops`.
2. The image has TWO Python environments: Airflow's and ours (`/opt/project-venv` with our
   pinned `requirements.txt`). The DAG files in `airflow/dags/` only say WHEN and in WHICH
   ORDER; every task runs our own code (`scripts/run_pipeline.py --only <step>`,
   `python -m jobs.<name>`). The logic can be tested and run without Airflow.
3. `common.config.load_env` now lets real environment variables win over `.env`
   (inside a container the database host is `db`, not `127.0.0.1`).
4. Six DAGs: `reference_data_nightly` (02:00), `quote_maintenance` (hourly),
   `database_backup` (03:00), `yearly_price_check` (daily in November), `guest_data_retention`
   (Mondays), `postcode_refresh` (by hand). A task that fails after its retries orders a
   JOB_FAILURE e-mail to the admin (`jobs/alerts.py`).

**Verify.**
```powershell
docker compose ps                                  # four airflow containers healthy
pytest -m airflow                                  # 9 tests: imports, schedules, defaults
pytest tests/jobs                                  # 6 tests: reminder, expiry, retention, ...
docker exec -e POSTGRES_DB=freight_test freight-airflow-scheduler airflow dags test quote_maintenance
```

**Errors on the way, in plain words.**
- pg_dump in the Airflow image is version 18; its dumps contain settings a version-16
  server does not know. The image installs `postgresql-client-16` for backups.
- The reconciliation writes its report to `docs/reports`, which did not exist in the
  container: the folder is now mounted.
- A failed first attempt marked the whole run FAILED even when the retry succeeded: a
  successful step now sets the run back to RUNNING.
- In a plain Python process the DAG folder is not on the import path; Airflow adds it
  itself, the test does the same.

## Step 3: gold - the reporting layer

**New terms.**
- **Star schema**: facts in the middle (things that happened: a request, a quote, a
  shipment; with numbers you add up) and dimensions around them (who, where, when, what:
  customer, lane, date, service). Each fact row carries the KEYS of its dimensions.
- **Surrogate key**: a plain number (1, 2, 3, ...) made for the report, instead of the
  business key (customer number + version).
- **SCD type 2** (slowly changing dimension): when a customer's data changes, the old row
  is kept with an end date and a new row starts. A quote from March finds the customer as
  they were in March.
- **Unknown member**: every dimension has a row with key -1 ("unknown", "guest"). A fact
  without a customer still finds a row, so Power BI never drops it.
- **KPI**: key performance indicator, a number management watches (win rate, time to quote).

**What and why.**
1. `dbt_project/models/gold/`: 7 dimensions, 6 facts, 7 KPI views. dbt reads `quote`
   (requests and quotes from the API), `ops.review_queue` and silver (shipments, invoices);
   migration V029 allowed `role_transform` to read them.
2. The money is never recalculated: gold takes the engine's stored amounts. Tests prove
   that gold adds up to exactly the same totals as `quote.quote` and `quote.quote_line`.
3. Privacy: no e-mail, phone, street, contact person, guest data or customer free text in
   gold (test `assert_gold_no_personal_data`). `report_reader` reads gold and nothing else
   (`tests/integration/test_gold.py`).
4. A dbt **exposure** (`_exposures.yml`) records that the Power BI report depends on these
   models: `dbt docs` shows the report at the end of the lineage graph.
5. The nightly run builds gold after silver and ref (step `gold` of `run_pipeline.py`).

**Verify.**
```powershell
python scripts\run_pipeline.py --only gold        # builds gold with its 82 tests
pytest -m gold                                    # report_reader: gold yes, everything else no
```

**What could go wrong.** A new dimension value (a new service type) gets its key only after
the next build; until then facts point to -1 "unknown". A failing gold test stops the nightly
run at the step gold and the admin gets an e-mail.

## 10 questions to answer about phase 12
1. Why does the API write e-mail orders instead of sending e-mails itself? *(Transactional
   outbox: the order exists exactly when the change was committed; a slow or broken mail
   server never slows down or breaks a quote.)*
2. How does the mailer make sure an e-mail is never sent twice, even with two mailers?
3. What happens after the 5th failed attempt, and where do you see it?
4. Why does the Airflow image have two Python environments?
5. Why do the DAG files contain no business logic?
6. What does "catchup off" mean, and what happened when Airflow started for the first time?
7. What is a star schema, and why does every dimension have a row with key -1?
8. Which tests prove that gold reports the same money as the quote tables?
9. Why can `report_reader` not see `quote.rfq`, and why is that good for Power BI?
10. What does `bootstrap.ps1` never overwrite, and why can it be run twice?

## Step 4: Power BI preparation

**What and why.** The report itself is built by hand in Power BI Desktop; everything it
needs is prepared and tested:
- [powerbi_guide.md](../powerbi_guide.md): connection (PostgreSQL connector, 127.0.0.1,
  database freight, user `report_reader`, Import mode), which tables, the relationships of
  the star schema, marking the date table, the four pages with every visual, refresh and
  common errors.
- [powerbi/measures.dax](../powerbi/measures.dax): every measure with a comment (e.g. the
  win rate counts only decided requests; Margin % is weighted by amount, not an average of
  percentages).
- [powerbi/theme.json](../powerbi/theme.json): the website colours.
- [powerbi/check_queries.sql](../powerbi/check_queries.sql): the same numbers straight from
  the database, to compare after a refresh (all 11 queries run as `report_reader`).

**New terms.** *Import mode*: Power BI copies the data into the report file and refreshes it
on demand (fast; our data changes once a night). *Measure*: a formula (DAX) that is
calculated for whatever the visual shows, e.g. per month. *Date table*: a table with one row
per day that Power BI uses for time calculations; it must have no gaps and no blanks - that
is why the "unknown" day has the date 2023-12-31.

## Step 5: one-command setup and final checks

**What and why.** A new computer (or a colleague) should get the whole platform with one
command, and anyone should be able to check it in one minute:
- `scripts\bootstrap.ps1`: tools -> `.env` with random secrets (never overwritten) -> `.venv`
  -> database, migrations, users -> rules, postcodes, dbt -> synthetic data -> all containers
  -> certificate, Keycloak settings and test users -> pipeline -> smoke test. Every step can
  run again; it stops with a clear message at the first error.
- `scripts\smoke_test.ps1`: every container healthy, every service answers, and the worked
  example through the real API with a real login token: 592.76 EUR. Prices depend on the
  day, so the API runs in test mode (fixed day 2026-11-02, database freight_test) for that
  moment and is switched back afterwards.
- Compose names and ports come from `.env` (`STACK_NAME`, `WEB_HTTPS_PORT`, ...), so a second
  stack can run next to the first one: that is how the fresh-clone test works
  (`bootstrap.ps1 -Instance freightclone -PortShift 1000`).
- `create_test_db.py` now also copies bronze, silver and the load history: the nightly run
  needs the loaded files, not only the finished reference data.
- Clean-up: four unused functions removed (found with `vulture`), placeholder READMEs
  replaced, no TODO markers; pypdf updated for a security fix; gitleaks clean.

**Errors on the way, in plain words.**
- The first nightly run on freight_test failed: the test database had the finished `ref`
  tables but no raw data, and its copied load history said every file was already loaded.
  dbt then rebuilt the postcodes from an empty bronze. Fix: copy bronze and silver too.
- The scans of the whole folder found "secrets" in `.env`, `.venv` and `node_modules` -
  files that never go into Git. The scan now looks only at the files Git would take.

**What the fresh-clone test found.** A second copy of the repository, set up with
`bootstrap.ps1 -Instance freightclone -PortShift 1000` next to the running stack, found
four faults that the first stack had never shown - which is exactly why the test exists:
1. Port 9080 was taken by another program on this PC (an audio service). `docker compose up`
   then fails halfway. Fix: bootstrap now checks every `*_PORT` of `.env` before starting
   and names the program that holds a port; you choose another port in `.env`.
2. `create_test_db.py` and `db_common.ps1` had the container name `freight-db` written in
   the code, so the clone copied into the *first* stack's container. The copy stopped at its
   first statement ("relation already exists"), so nothing was changed there (checked).
   Fix: the name now comes from `STACK_NAME` (`common.config.stack_name()`).
3. The API compared the token issuer with a fixed `https://localhost:8443/...`, but the
   clone's Keycloak answers on 9443: every login was refused (401). Fix: compose passes
   `API__AUTH__ISSUER` from `KEYCLOAK_HOSTNAME`.
4. A second pipeline run in the clone reported "Reference data 99.15 %": all 25 toll rows
   had the wrong year. Since phase 8 there are toll tables for 2026 and 2027, but the
   reconciliation used (weight class, axles, CO2 class) as key - the later row overwrote
   the earlier one, and the database's row order decided which year was compared. The
   first run passed by luck. Fix: the start date is part of the key; now 2,979 of 2,979
   rows (50 toll rows instead of 25).

**What the first full E2E run found.** Switching the stack to test mode recreates the
Airflow containers on freight_test - and the scheduler at once started the "missed" nightly
run there. The test's own run overlapped with it and looked into gold while the other run
was rebuilding it ("relation gold.fact_quote does not exist"). Fix: in test mode
`AIRFLOW_USE_JOB_SCHEDULE=false` (Airflow then starts no scheduled runs, only the ones a test
asks for), and `npm run e2e` refuses to start without it. Rule: a test must own everything
that happens in its database while it runs.

Lesson: anything that names a container, port or address must come from one setting. Grep
for the literal values (`freight-db`, `8443`) when adding a new script.
