# Runbook

Day-to-day commands and troubleshooting. All commands run in PowerShell from the
project root with the virtual environment active (`.venv\Scripts\Activate.ps1`).

## Database

### Daily commands
| Task | Command |
|---|---|
| Start the database | `docker compose up -d` |
| Status (expect `healthy`) | `docker compose ps` |
| Last log lines | `docker compose logs db --tail 50` (add `-f` to follow) |
| Stop (data kept) | `docker compose stop` |
| Start again | `docker compose start` |
| Remove container (data kept in volume) | `docker compose down` |
| Migration status | `python scripts\migrate.py --status` |
| Apply new migrations | `python scripts\migrate.py` (`--dry-run` to preview) |
| Create / update login users | `python scripts\create_db_users.py` |
| Database tests | `pytest -m db -v` |
| All tests and lint | `pytest` · `ruff check .` |
| SQL console | `docker exec -it freight-db psql -U <admin user> -d freight` |
| Backup | `.\scripts\backup_db.ps1` → `backups\freight_<date>_<time>.dump` |
| Restore test | `.\scripts\restore_db.ps1` (`-BackupFile <path>`, `-Keep`) |
| Fresh empty database | `.\scripts\reset_db.ps1` (type RESET; `-NoBackup` only if backup is impossible) |

### Adding a structure change
1. Create `sql/migrations/V009__short_description.sql` (next free number, lower case).
2. Write the change; no `BEGIN`/`COMMIT` in the file; add `COMMENT ON` for new tables
   and columns; grant privileges for new tables if the schema defaults do not cover them.
3. `.\scripts\backup_db.ps1`, then `python scripts\migrate.py --dry-run`, then
   `python scripts\migrate.py`.
4. Update `docs/data_dictionary.md` and `tests/integration/expected_schema.yaml`,
   then `pytest -m db`.
5. Never edit a migration that has been applied; fix mistakes with another migration.

### psql commands
| Command | Shows |
|---|---|
| `\dn+` | schemas with owner, privileges, description |
| `\dt+ quote.*` | tables of a schema with size and description |
| `\d+ quote.quote` | one table: columns, defaults, comments, indexes, checks, keys, triggers |
| `\du` | roles and login users |
| `\x` | toggle one-column-per-line display |
| `\q` | quit |

## Business rules and dbt

| Task | Command |
|---|---|
| Validate the YAML files only | `python -X utf8 -c "from common.rules_schema import load_rules_config; load_rules_config(); print('valid')"` |
| Show the difference to the database | `python scripts\load_business_rules.py --dry-run` |
| Load the rules | `python scripts\load_business_rules.py` |
| Correction of a version in use (rare) | `python scripts\load_business_rules.py --allow-history-change` |
| Values valid today | `SELECT rule_table, rule_code, value, value_status FROM ref.v_rules_current ORDER BY 1, 2;` |
| Load history | `SELECT load_ts, status, rows_loaded, message FROM ops.load_log WHERE source_type = 'CONFIG' ORDER BY load_ts;` |
| dbt check / seeds / tests | `.\scripts\dbt.ps1 debug` · `seed` · `test` |
| Recreate seed tables after a type change | `.\scripts\dbt.ps1 seed --full-refresh` |
| dbt documentation | `.\scripts\dbt.ps1 docs generate`, `.\scripts\dbt.ps1 docs serve --port 8081 --host 127.0.0.1` (stop with Ctrl+C) |

Changing a rule: [how_to_change_a_rule.md](how_to_change_a_rule.md).

## Geography

| Task | Command |
|---|---|
| Load the newest GeoNames download | `python -m ingestion.loaders.geonames` (or give the zip path) |
| Rebuild postcodes and areas, run all dbt tests | `.\scripts\dbt.ps1 build` |
| Postcode areas that do not exist | `.\scripts\dbt.ps1 show --select missing_plz2_areas` |
| Show the zone map | `python scripts\generate_zone_map.py --check` |
| Distance plausibility | `python scripts\geo_plausibility_report.py` |
| Redraw the zone map picture | `python scripts\plot_zone_map.py` |

### Refresh GeoNames (quarterly)
1. Download https://download.geonames.org/export/zip/DE.zip to
   `data\raw\geonames\<YYYY-MM-DD>\DE.zip` (browser or `curl -L --fail -o ...`).
2. `.\scripts\backup_db.ps1`
3. `python -m ingestion.loaders.geonames` (an unchanged file is skipped).
4. `.\scripts\dbt.ps1 build`: silver and ref are rebuilt from the latest load; review
   warnings (e.g. postcodes without state) and test failures.
5. Compare: number of postcodes, new or removed postcodes, island postcodes still present.
6. The distance cache is refreshed automatically after a GeoNames reload: `dbt build`
   updates `ref.postal_code_source` to the new load, and every cached distance from an
   older load is recomputed and overwritten on its next use (decision 38). No manual step.
7. If `assert_zone_map_matches_calculation` warns, areas would move between zones.
   Regenerate the zone map **only if the business agrees** (it changes prices):
   `python scripts\generate_zone_map.py`, review `git diff`, then
   `.\scripts\dbt.ps1 seed --select tariff_zone_map`.

## Synthetic data

| Task | Command |
|---|---|
| Generate all files (empties `data/raw/synthetic/` and `data/ground_truth/` first) | `python -m data_generator.cli generate` |
| Generate one source | `python -m data_generator.cli generate --source shipments` |
| Check the files on disk against the expected manifest | `python -m data_generator.cli verify` |
| Run the generator tests | `pytest tests/synthetic -m db` |

The database must be running (postcodes, zones and rules come from it).

**After a deliberate change** (config, generator code, or a GeoNames refresh): generate,
run `pytest tests/synthetic -m db` (the reproducibility tests fail until the manifest is
updated, the other tests must pass), check the worked example in
`data/ground_truth/example_expected.csv`, then `python -m data_generator.cli
update-manifest`, run the tests again and commit the new `expected_manifest.json`
together with the change.

## Data pipeline

| Task | Command |
|---|---|
| Run everything | `python scripts\run_pipeline.py` |
| From a step / one step | `python scripts\run_pipeline.py --from-step dbt` / `--only review` |
| Load new or corrected files | `python -m ingestion.cli load` (`--dry-run` first to see what happens) |
| Load one file | `python -m ingestion.cli load --file data\raw\synthetic\tariffs\customer_2238.xlsx` |
| Run the extractors | `python -m ingestion.cli extract` |
| Review queue | `python scripts\sync_review_queue.py`, then the queries in `docs/data_quality.md` |
| Reconcile (synthetic data) | `python scripts\reconcile_ground_truth.py` -> `docs/reports/phase-06-reconciliation.md` |
| Last runs | `SELECT * FROM ops.run_summary WHERE dag = 'data_pipeline' ORDER BY started DESC;` |
| Load history | `SELECT file_name, source_name, logical_key, file_version, status, rows_loaded, message FROM ops.load_log ORDER BY load_ts DESC;` |

**A new or corrected file arrives:** copy it into its folder under `data\raw\...`, run
`python -m ingestion.cli load --dry-run`, then `python scripts\run_pipeline.py`. A file
with new content for an existing period becomes the next version; an identical file is
skipped; a file matching no pattern is logged `UNKNOWN_FILE` (add a source to
`config/sources.yaml` if it is a new kind of file).

**A file failed:** `ops.load_log.message` says why ("not a readable Excel file", "header
does not match the catalogue", "open in another program or locked"). Fix the file, run
the load again. Nothing of the failed file was written.

**An extractor or a dbt rule changed:** raise `VERSION` in the extractor module (it
extracts again; silver uses the newest run), then `python scripts\run_pipeline.py
--from-step extract`.

**Manual decision (customer name):** add a row to `dbt_project\seeds\customer_alias_manual.csv`,
`python scripts\run_pipeline.py --from-step dbt`; the review item resolves itself.

## Pricing engine
| Task | Command |
|---|---|
| Price a request | `python -m pricing_engine.cli price pricing_engine\examples\request_4711.json` |
| Price with another issue date | `... price <file> --today 2026-10-27` |
| Price and save request and quotes | `... price <file> --save` (same request id again: nothing written) |
| Explain a saved quote from its trace | `python -m pricing_engine.cli explain Q-2026-000088 [--version 2]` |
| Re-price the shipment history (about 40 s) | `python scripts\crosscheck_pricing.py` (report `docs/reports/phase-07-crosscheck.md`) |
| Quotes waiting for approval | `SELECT entity_id, detail FROM ops.review_queue WHERE entity IN ('QUOTE', 'RFQ') AND resolved_at IS NULL;` |

After a rule load (`load_business_rules.py`) or a pipeline run, a long-running process
must clear its snapshot cache (`engine.CACHE.clear()`); the CLI loads a fresh snapshot
on every call.

**A quote waits for approval (PENDING_APPROVAL)**: `decision_reasons` lists every reason
(docs/pricing_rules.md, step 16); `explain` shows the numbers behind it.
**A request was not priced (NEEDS_APPROVAL)**: the review item (entity RFQ) names the
reason, e.g. `NO_TARIFF_NO_HISTORY` when no price list is valid on the pickup date.

### Yearly price update (deadline: 1 December)
Customers ask for pickups in January from early December on. Every quote uses the rows
valid on its **pickup date**, so next year's prices must be loaded before 1 December.

**Checklist** (next year = Y, e.g. 2027; files valid from Y-01-01):

| # | What | Where it comes from | Loaded by | Done when |
|---|---|---|---|---|
| 1 | Standard price list Y | pricing (Excel) | pipeline (`ref.tariff`, `ref.tariff_line`) | `STD-Y0101` exists |
| 2 | Customer and group price lists Y | sales (Excel) | pipeline | one list per customer / group with a list today |
| 3 | Part load and FTL rates Y | pricing (Excel) | pipeline (`ref.part_load_rate`, `ref.ftl_rate`) | rows valid on Y-01-04 |
| 4 | Surcharge catalogue Y (incl. TOLL %, EXPRESS %, INSURANCE) | pricing (Excel) | pipeline (`ref.surcharge_rule`) | every charge code of the current catalogue |
| 5 | Cost rates and cost extras Y | operations (Excel) | pipeline (`ref.cost_rate`, `ref.cost_extra`) | every subcontractor, zone and weight bracket |
| 6 | Toll table Y | pricing (PDF) | pipeline (`ref.toll_rate`) | one rate per vehicle class (scenario test `test_every_vehicle_has_one_toll_rate` with the new date) |
| 7 | Contracts Y (renewals) | sales (Word/PDF) | pipeline (`ref.customer_contract`) | every customer with a contract today has one valid on Y-01-04 |
| 8 | Business rules | `config/business_rules.yaml` | `load_business_rules.py` | versions are open-ended; change only if a value changes (new version from Y-01-01) |
| 9 | VAT | law | `load_business_rules.py` | open-ended; check for legal changes |

**Re-delivered files (decision 92):** for price lists, surcharges, rates, cost rates and
extras, and toll, a newer version of a file replaces only the validity periods (price
list + "gültig vom" start) it contains. Periods found only in older versions stay.

| Delivered file | Result |
|---|---|
| only next year (2027) | 2027 added, 2026 stays from the earlier version |
| only a corrected current year (2026) | 2026 replaced, 2027 stays |
| both years | both replaced by the new file |

A period can therefore not be removed by leaving it out of a file: to shorten it, deliver
it again with the shorter validity; to withdraw it completely, ask for a correction in the
database (`docs/open_questions.md`). Which version a price comes from:
`SELECT tariff_id, file_version, source_file FROM silver.tariff ORDER BY 1;`

**Lessons from the 2027 practice run (phase 8):**
- After the run, `ops.v_file_version` shows the re-delivered files as version 2 and the new
  files as version 1; nothing is overwritten.
- Missing contract renewals show up only in the contract check below, never as an error.
- Diesel months are not part of the yearly update: until the December index is published,
  January quotes carry `DIESEL_PROVISIONAL`.

Steps:
1. Put the new files into their source folders; run `python scripts\run_pipeline.py`
   (new files become new file versions; nothing old is overwritten).
2. Check coverage for a January date (all counts must be above 0; contracts: compare with
   today):
   ```sql
   SELECT 'tariff' AS what, count(*) FROM ref.tariff WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to)
   UNION ALL SELECT 'part_load_rate', count(*) FROM ref.part_load_rate WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to)
   UNION ALL SELECT 'ftl_rate', count(*) FROM ref.ftl_rate WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to)
   UNION ALL SELECT 'surcharge_rule', count(*) FROM ref.surcharge_rule WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to)
   UNION ALL SELECT 'cost_rate', count(*) FROM ref.cost_rate WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to)
   UNION ALL SELECT 'cost_extra', count(*) FROM ref.cost_extra WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to)
   UNION ALL SELECT 'toll_rate', count(*) FROM ref.toll_rate WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to)
   UNION ALL SELECT 'contract', count(*) FROM ref.customer_contract WHERE valid_from <= '2027-01-04' AND (valid_to IS NULL OR '2027-01-04' < valid_to);
   ```
   Customers with a contract today but none for the new year:
   ```sql
   SELECT k.customer_no FROM ref.customer_contract AS k
   WHERE k.valid_from <= '2026-12-31' AND (k.valid_to IS NULL OR '2026-12-31' < k.valid_to)
     AND NOT EXISTS (SELECT 1 FROM ref.customer_contract AS n WHERE n.customer_no = k.customer_no
                     AND n.valid_from <= '2027-01-04' AND (n.valid_to IS NULL OR '2027-01-04' < n.valid_to));
   ```
   (2027 practice run: 3935, 4800, 5136, 5804 - deliberately not renewed.)
3. Price test requests with a January pickup (edit `pickup_date` in a copy of
   `pricing_engine\examples\request_4711.json` and `request_guest.json`, plus a part load
   and a full truck): every option must come from a price list (`source TARIFF`) and must
   not show `REFERENCE_DATA_MISSING` or `HISTORY_FALLBACK`.
4. Restart the API (phase 9) or clear its snapshot cache.

**What happens to quotes for next-year pickups until the data is loaded:**

| Missing for year Y | Effect on a quote with a pickup in Y |
|---|---|
| Groupage price list | base freight from the price history (`HISTORY_FALLBACK`, always review); no history for the lane -> not priced (`NO_TARIFF_NO_HISTORY`, request NEEDS_APPROVAL) |
| Part load / FTL rates | same as above |
| Surcharge catalogue | every requested surcharge is left out and the quote goes to review (`REFERENCE_DATA_MISSING`); without a catalogue toll % also the toll |
| Cost rates or cost extras | cost and margin unknown -> review (`REFERENCE_DATA_MISSING`) |
| Toll table | full trucks without contract: toll left out -> review |
| Contract renewal | **no review:** the customer is priced like a customer without contract (no discount, floater diesel, catalogue toll; own or group list if one is valid). Renew contracts in time or check the contract count in step 2 |
| Diesel index of the month before pickup | not an error: the latest month is used, warning `DIESEL_PROVISIONAL` |

Nothing is shown to a customer with missing data except the contract case: every other
case waits for a person. The review queue (`entity IN ('QUOTE', 'RFQ')`) shows them.

## Acceptance tests
| Task | Command |
|---|---|
| Run the set (about 40 s with the mutation check) | `pytest -m acceptance` |
| Report for the case table | `python -m tests.acceptance.runner --report` |
| After a deliberate rule or price change | rebuild REFERENCE/HAND rows (`python -m tests.acceptance.build_expected --hand`), review the differences, rerun |
| After reviewing changed BASELINE cases | `python -m tests.acceptance.runner --write-baseline`, update `docs/acceptance/baseline_review.md` |

The clock of the set is fixed (2026-11-02); when the dates of the set run out of the price
validity, move the clock and the pickup dates together and rebuild the expected answers.

| Over HTTP (phase 9) | Command |
|---|---|
| In-process (TestClient on freight_test, rolled back) | `python -m tests.acceptance.runner --driver http-inprocess` |
| Against the running stack over HTTPS with real tokens (test mode, see "Tests against the containers") | `python -m tests.acceptance.runner --driver http --base-url https://localhost:8443 --report` |

## Start the stack (phase 11)

Everything runs in Docker behind Caddy at **https://localhost:8443** (decision 121).

| Step | Command | Once / always |
|---|---|---|
| 1. New keys in `.env` (Keycloak) | copy the "Login and HTTPS" lines of `.env.example` into `.env`, fill the passwords | once |
| 2. Keycloak's database and user | `python scripts\create_keycloak_db.py` | once (safe to repeat) |
| 3. Build and start | `docker compose build api web` · `docker compose up -d` | after code changes / always |
| 4. Caddy's root certificate | `powershell -File scripts\export_caddy_root.ps1` -> `certs\caddy-root.crt` | once (the CA is kept in volume `freight_caddy_data`) |
| 5. Test users (dev only) | `python scripts\keycloak_dev_import.py` (and `python scripts\seed_dev_users.py --acceptance`) | once per Keycloak database |
| State | `docker compose ps` (all `healthy`; Keycloak needs about a minute at the first start) | |
| Stop | `docker compose stop` | |

**Trust the local certificate (you do this once).** The browser warns about
`https://localhost:8443` until Windows trusts Caddy's root certificate:

```powershell
powershell -File scripts\export_caddy_root.ps1          # shows subject and SHA-256 fingerprint
Import-Certificate -FilePath certs\caddy-root.crt -CertStoreLocation Cert:\CurrentUser\Root
```

Windows shows a security warning with the fingerprint: compare it with the one the script
printed, then confirm. Restart the browser. Remove it again in `certmgr.msc` ->
"Vertrauenswürdige Stammzertifizierungsstellen" -> "Caddy Local Authority". Only your
user trusts it, only for certificates Caddy on this computer issues. Python tools use
`certs\caddy-root.crt` directly; Windows `curl.exe` needs `--ssl-no-revoke --cacert
certs\caddy-root.crt` (a private CA has no revocation list).

## Accounts and Keycloak

| Task | How |
|---|---|
| Keycloak admin console | https://localhost:8443/auth/admin, user `KEYCLOAK_ADMIN_USER` / `KEYCLOAK_ADMIN_PASSWORD` from `.env` (realm "master"); switch to realm "freight" top left |
| A new customer registers | website "Registrieren" -> Keycloak form -> the first login creates the account as PENDING ("Ihr Konto wird geprüft") |
| Link a pending account to its customer | website as admin -> "Konten" (/admin/users) -> customer number (suggested from the e-mail domain) -> "Zuordnen und freischalten" |
| Suggest customers by e-mail domain | row in `app.customer_domain` (domain, customer, approved_by/at) |
| Make someone an analyst or admin | BOTH: website "Konten" -> role; and Keycloak admin console -> realm freight -> Users -> the user -> Role mapping -> assign `analyst` / `admin`. The user logs in again. |
| Block an account | website "Konten" -> "Sperren" (also disable the user in Keycloak to stop logins) |
| Reset a password | the user clicks "Passwort vergessen?" on the login page and gets an e-mail (phase 12); or admin console -> Users -> the user -> Credentials -> Reset password (temporary) |
| A new self-registered user | must confirm the e-mail address first (link in the e-mail, phase 12), then waits as PENDING until linked |
| Locked out after wrong passwords | brute-force protection: wait (up to 15 min) or admin console -> Users -> the user -> unlock |
| Test users (dev) | `kunde4711`, `kunde2250`, `gesperrt4711`, `analyst`, `admin`, `neukunde` (pending), `kunde<no>` for acceptance customers; password `KEYCLOAK_TEST_PASSWORD` |

Never run `keycloak_dev_import.py` against a production Keycloak (test users and the
password client "test-runner").

## Quote API

Details and every endpoint: [api.md](api.md); protection: [security.md](security.md).

| Task | Command |
|---|---|
| Build the image / start / stop | `docker compose build api` / `docker compose up -d` / `docker compose stop api` |
| Is it alive / ready? | `curl.exe --ssl-no-revoke --cacert certs\caddy-root.crt https://localhost:8443/api/ready` |
| Container state and health | `docker compose ps`, `docker inspect --format "{{.State.Health.Status}}" freight-api` |
| Logs (JSON lines) | `docker logs freight-api --tail 50` · follow: `docker logs -f freight-api` |
| One request in the logs | `docker logs freight-api 2>&1 \| Select-String "<X-Request-ID of the answer>"` |
| State, cache, pool, e-mail orders | `GET /api/v1/admin/status` as admin (docs/api.md, "Trying it yourself") |
| Reload reference data now | `POST /api/v1/admin/cache/refresh` (otherwise automatic within 5 s after a pipeline run or rule load) |
| Development accounts (once per database) | `python scripts\seed_dev_users.py` (`--acceptance`, `--dbname freight_test`) |

## Quote documents (PDF / Excel)

| Task / problem | How |
|---|---|
| Where are the files? | `quotes\<year>\<quote>-v<version>-<de or en>.<pdf or xlsx>` (mounted into the API container, git-ignored); index in `quote.quote_document` |
| Download by hand | quote page "PDF herunterladen" / "Excel herunterladen", or docs/api.md "Trying it yourself" |
| 409 `DOCUMENT_NOT_AVAILABLE` | the price is still being checked (PENDING_APPROVAL): approve first |
| A document must be made again (layout changed) | it is regenerated only for a new version; for the same version delete the file AND its row in `quote.quote_document` (the next download makes it new) |
| Log "document missing or changed, generated again" | someone changed or deleted a file below `quotes\`: check who; the new file replaces it |
| `PermissionError` under /app/quotes | the folder `quotes\` must exist and be writable (Docker Desktop: file sharing for the drive) |
| PDF on Windows outside Docker | not possible without GTK/Pango: generate through the container |
| Check a file's totals | `python scripts\read_quote_document.py <file>` (only files this platform generated) |

## Tests against the containers (test mode, freight_test)

Never run HTTP tests against the development database (the E2E runner refuses):

```powershell
python scripts\create_test_db.py                 # create or refresh freight_test (about 30 s)
$env:API_POSTGRES_DB = "freight_test"; $env:API_FIXED_TODAY = "2026-11-02"
$env:API_RATE_LIMIT_GUEST = "100000/hour"; $env:API_RATE_LIMIT_CUSTOMER = "100000/hour"
$env:API_RATE_LIMIT_POSTCODE = "100000/minute"
$env:AIRFLOW_USE_JOB_SCHEDULE = "false"          # Airflow: only the runs the tests start
docker compose up -d                             # ALL services, in this window (see below)
python scripts\keycloak_dev_import.py           # test users (skipped if there)
pytest -m "api or live"                          # API tests (in-process + over HTTPS)
python -m tests.acceptance.runner --driver http --base-url https://localhost:8443
cd web; npm run e2e; cd ..                       # browser tests
# back to the development database (new PowerShell window, or):
Remove-Item Env:API_POSTGRES_DB, Env:API_FIXED_TODAY, Env:API_RATE_LIMIT_GUEST, Env:API_RATE_LIMIT_CUSTOMER, Env:API_RATE_LIMIT_POSTCODE, Env:AIRFLOW_USE_JOB_SCHEDULE
docker compose up -d
```

**Careful:** `docker compose up -d <service>` in a window WITHOUT these variables
recreates the API container in normal mode (development database). Always start the
stack from the window where the variables are set, and check:
`docker compose exec api printenv POSTGRES_DB` -> `freight_test`.
Refresh freight_test after every pipeline run or rule change you want to test (it is a
copy).

## Website

Details: [website.md](website.md). All commands in `web\` (PowerShell: `cd web`).

| Task | Command |
|---|---|
| Install the packages (first time, after a pull) | `npm ci`, then `npm run e2e:install` (an install replaces the test browser in node_modules) |
| Development server on http://localhost:5173 (reloads on save); `/api` and the login go to the stack at https://localhost:8443 | `npm run dev` (needs `certs\caddy-root.crt`) |
| All checks (types, lint, format, component tests, build, bundle budget) | `npm run check` |
| Component tests only / while editing | `npm test` / `npm run test:watch` |
| Regenerate the API types after an API change (from the code, no running API needed) | `npm run gen:api`, then `npm run check` |
| Check that the API types are up to date | `npm run check:api` |
| Bundle size report | `npm run build; npm run size` |
| Build the website image / start it | `docker compose build web` / `docker compose up -d` -> https://localhost:8443 |
| E2E tests (stack in test mode, see above) | `npm run e2e` |
| Open the last E2E report | `npm run e2e:report` |

The E2E tests log in through Keycloak's page, write screenshots to
`docs/images/website/` and stop and start the API container once (test 9). After a code
change of the website, rebuild the image (`docker compose build web`).

**Reading a Playwright report:** `npm run e2e:report` opens it in the browser: one row per
test; a failed test shows the error, a screenshot of the moment it failed and a trace
(every step with the page before and after, network calls, console) - open the trace and
click through the steps to see where it went wrong.

## One-command setup (phase 12)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1
```
Checks the tools, creates `.env` with random secrets (only if missing), installs the Python
packages, starts the database, applies migrations, creates users and the Keycloak/Airflow
databases, loads rules and postcodes, generates the synthetic data, starts every container,
imports the test users, runs the pipeline and ends with the smoke test. Safe to run again.
`-NoAirflow` starts only the core services; `-Instance <name> -PortShift <n>` creates a
second, independent stack (new `.env` only). Such a second stack is meant for setup tests:
API, tokens, mail and Airflow work, but browser login is refused there, because the realm
allows redirects only to `https://localhost:8443` (`infra/keycloak/realm-freight.json`).

Smoke test alone: `powershell -File scripts\smoke_test.ps1` (every container healthy, every
service answers, the worked example through the API = 592.76 EUR; the API runs in test
mode for that moment and is switched back).

## Daily operations

| When | What | Where |
|---|---|---|
| Every morning | read the morning summary e-mail ("Morgenbericht"): status SUCCESS? failed e-mails 0? | Mailpit / the admin mailbox |
| Every morning | approval queue: quotes waiting, oldest wait (KPI tiles) | website "Freigaben" |
| Every morning | Airflow: all DAGs green, no failed task | http://127.0.0.1:8081 |
| Daily | open review items of the pipeline (data quality) | `ops.review_queue` / Power BI page 3 |
| New accounts | link pending accounts to their customer | website "Konten" |
| Mondays | backups present (7 daily, 4 weekly) | `docker run --rm -v freight_backups:/b alpine ls -l /b/daily /b/weekly` |
| November | yearly price alert e-mails -> load next year's prices before 1 December | "Yearly price update" |

## Airflow

| Task | How |
|---|---|
| UI | http://127.0.0.1:8081, user `AIRFLOW_ADMIN_USER`, password `AIRFLOW_ADMIN_PASSWORD` (`.env`) |
| Start / stop only Airflow | `docker compose --profile ops up -d` / `docker compose stop airflow-apiserver airflow-scheduler airflow-dag-processor` |
| Run a DAG now | UI -> DAG -> Trigger; or `docker exec freight-airflow-scheduler airflow dags trigger <dag>` |
| Run a DAG once on the test database | `docker exec -e POSTGRES_DB=freight_test -e API__FIXED_TODAY=2026-11-02 freight-airflow-scheduler airflow dags test <dag>` |
| Pause a DAG | UI toggle, or `airflow dags pause <dag>` |
| Logs of a task | UI -> run -> task -> Logs (volume `freight_airflow_logs`) |
| After a code change in jobs/, scripts/, dbt_project/ | `docker compose build airflow-init; docker compose up -d` (the code is copied into the image; the DAG files are mounted) |
| DAG import errors | `docker exec freight-airflow-scheduler airflow dags list-import-errors`; `pytest -m airflow` |

Run status of the pipeline: `SELECT * FROM ops.run_summary ORDER BY started DESC LIMIT 5;`
A failed task retries twice (2, then 4 minutes); after that the admin gets a JOB_FAILURE
e-mail and the run is FAILED in `ops.run_summary`. Fix the cause, then "Clear" the failed
task in the UI (it runs again with the same run id).

## Mailer

| Task | How |
|---|---|
| See e-mails (local) | http://127.0.0.1:8025 (Mailpit) |
| Mailer state | `docker compose ps mailer` (healthy = a round in the last 3 minutes); `docker logs freight-mailer --tail 50` |
| Waiting / failed orders | `SELECT template, status, attempts, last_error, next_attempt_at FROM ops.email_outbox WHERE status <> 'SENT' ORDER BY id DESC;` |
| Send a FAILED order again | `UPDATE ops.email_outbox SET status = 'PENDING', attempts = 0, next_attempt_at = now() WHERE id = <id>;` |
| Real mail server (go-live) | `.env`: `SMTP_HOST`, `SMTP_PORT` (and TLS/credentials in `mailer/config.py` if the server needs them), `MAIL_FROM`; `docker compose up -d mailer`; `python scripts\keycloak_realm_settings.py` for Keycloak |
| Team addresses | `SALES_EMAIL`, `ANALYST_EMAIL`, `ADMIN_EMAIL` in `.env`, then `docker compose up -d mailer` |

## Backups and restore (phase 12)

- Automatic: `database_backup` at 03:00 writes `freight-<date>.dump` and
  `keycloak-<date>.dump` into the volume `freight_backups` (7 daily, 4 weekly). Sundays the
  newest dump is restored into `freight_restore_check` and compared table by table.
- By hand: `.\scripts\backup_db.ps1` (into `backups\`), or
  `docker exec freight-airflow-scheduler /opt/project-venv/bin/python -m jobs.backup dump`.
- Copy a dump out: `docker run --rm -v freight_backups:/b -v ${PWD}\backups:/out alpine cp /b/daily/<file> /out/`
- Restore check now: `docker exec freight-airflow-scheduler /opt/project-venv/bin/python -m jobs.backup restore-check --force-restore`
- Restore for real (data loss of everything after the dump!): stop api, mailer and Airflow,
  then `.\scripts\restore_db.ps1 -BackupFile backups\<file>` (tests into a copy first, see
  "Database"), then start again. Keycloak: restore `keycloak-*.dump` the same way into the
  database `keycloak` with Keycloak stopped.

## Rotating secrets

| Secret | Steps |
|---|---|
| Database user passwords (`INGEST_PASSWORD`, `DBT_PASSWORD`, `API_PASSWORD`, `REPORT_PASSWORD`) | new value in `.env` -> `python scripts\create_db_users.py` -> `docker compose up -d` (api, mailer, airflow read it at start) -> update Power BI credentials |
| `KEYCLOAK_DB_PASSWORD` / `AIRFLOW_DB_PASSWORD` | `.env` -> `python scripts\create_keycloak_db.py` / `create_airflow_db.py` -> `docker compose up -d` |
| `KEYCLOAK_ADMIN_PASSWORD` | change it in the admin console (master realm -> user) and in `.env` (the bootstrap value is used only for a new database) |
| `AIRFLOW_ADMIN_PASSWORD` | `.env` -> `docker compose up -d airflow-apiserver` (the password file is written at start) |
| `AIRFLOW_FERNET_KEY` | only with Airflow's key rotation (`airflow rotate-fernet-key` with old and new key); we store no connections in Airflow, so a new key is safe |
| `API_LOG_SALT` | `.env` -> `docker compose up -d api` (older log hashes can no longer be compared) |
| Admin database password (`POSTGRES_PASSWORD`) | `ALTER ROLE <admin> PASSWORD '...'` in psql, then `.env` |

Never put a secret into a file under Git; `bootstrap.ps1` never overwrites `.env`.

## Incidents

| Situation | First steps |
|---|---|
| Website down | `docker compose ps`; restart the unhealthy container (`docker compose up -d <service>`); `docker logs freight-web --tail 50` |
| Quotes wrong after the nightly run | Airflow: which step ran; `ops.run_summary`; `python scripts\crosscheck_pricing.py`; the API keeps its snapshot until `ref.build_info` changes - rerun `--only dbt` after a fix |
| JOB_FAILURE e-mail | Airflow UI -> task log; fix; "Clear" the task |
| No e-mails arrive | mailer healthy? `ops.email_outbox` pending with `last_error`? mail server reachable? |
| Database full or broken | stop api/mailer/Airflow, check `docker system df`, restore the newest checked dump |
| Suspected data leak | stop the web container (`docker compose stop web`), rotate secrets (above), keep the logs, inform data protection |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Website stays on "Wird geladen ..." up to 15 s, then shows no login | the hidden login frame is blocked or Keycloak is down | `docker compose ps` (keycloak healthy?), browser console; the Caddyfile must let `silent-check-sso.html` be framed by the site |
| Login page says "Invalid parameter: redirect_uri" | the site was opened under another address (e.g. 127.0.0.1) | use https://localhost:8443 or http://localhost:5173 |
| 401 `TOKEN_INVALID` everywhere | token from another address (issuer) or Keycloak's keys changed | log out and in; `docker compose restart api` refetches the keys |
| 403 `ROLE_MISSING` | the role is set in the website but not granted in Keycloak (or the reverse) | grant both (see "Accounts and Keycloak"), log in again |
| Browser: "Ihre Verbindung ist nicht privat" | Caddy's root certificate not trusted | "Trust the local certificate" above |
| E2E: `Executable doesn't exist ... chrome-headless-shell` | `npm install` replaced the test browser | `npm run e2e:install` |
| `UnicodeEncodeError` / "Logging error" in dbt output | Windows console code page | `scripts\dbt.ps1` sets UTF-8; run dbt through it |
| `ModuleNotFoundError: No module named 'common'` | a script run from another folder | run from the project root (`cd` there first) |
| dbt unit test fails with `cast(null as ARRAY)` | dbt cannot mock tables with array columns | test the model without array columns (see `customer_match_decision`) |
| reconciliation target missed | a rule, a seed or a source file changed | read `docs/reports/phase-06-reconciliation.md`, fix the cause, run the pipeline again |
| `verify` reports `different:` files | settings, generator code or the postcode load changed | find the cause; if intended, `update-manifest` (see Synthetic data) |
| `error during connect` from any docker command | Docker Desktop not running | Start Docker Desktop, wait for "Engine running" |
| `port is already allocated` on start | another PostgreSQL uses the port | set `POSTGRES_PORT=5433` in `.env`, `docker compose up -d`, use 5433 in DBeaver |
| bootstrap: `STOPPED: port WEB_HTTP_PORT=... is used by ...`, or `ports are not available ... bind` | another program (e.g. an audio or VPN service) listens on that host port | choose a free port for that key in `.env` (`Get-NetTCPConnection -LocalPort <n>` shows the owner) and run bootstrap again |
| Status `unhealthy` or restarting | database cannot start | `docker compose logs db --tail 100`; disk full? volume damaged? |
| `Cannot connect to PostgreSQL at 127.0.0.1:5432` | container stopped | `docker compose up -d` |
| Connections take about 10 seconds | host is `localhost` (Windows tries IPv6 first) | use `127.0.0.1` in `.env` and DBeaver |
| `password authentication failed` (admin) | `.env` changed after the volume was created | the admin password is set only on first start; change it with `ALTER ROLE` in psql or reset |
| `password authentication failed` (other users) | `.env` password changed | `python scripts\create_db_users.py` |
| `permission denied for schema ...` | wrong user for the task, or expected | check the user table in the README; report users only read gold |
| `migrate.py`: "was changed after it was applied" | an applied migration file was edited | `git restore sql/migrations/<file>`; put the change into a new migration |
| `migrate.py`: "failed and was rolled back" | SQL error in a new migration | read the error, fix the (not yet applied) file, run again |
| Tests show `skipped ... Database not reachable` | database not running | `docker compose up -d` |
| `current transaction is aborted` in psql | an earlier statement in the transaction failed | `ROLLBACK;` and start again |
| psql shows `freight-#` and waits | missing `;` | type `;` and Enter |
| Changes to `POSTGRES_INITDB_ARGS` have no effect | only applied when the volume is created | backup, `.\scripts\reset_db.ps1` |
| Disk filling up | old backups, Docker images | delete old files in `backups\`; `docker system df` |
| Loader: "The configuration files are invalid" | YAML mistake | the list names file, key and problem; fix and rerun |
| Loader: "REFUSED ... (marked !!)" | a value of a version in use was changed | end the version and add a new one (how_to_change_a_rule.md) |
| Loader: `duplicate key` / `line N` | key written twice or wrong indentation | fix the YAML at that line (spaces, no tabs) |
| `Env var required but not provided` (dbt) | dbt started directly | use `.\scripts\dbt.ps1 ...` |
| API: "The quote API cannot start, the settings are wrong" | a value in `.env` / `config/api.yaml` is missing or wrong (e.g. `API_LOG_SALT`, or dev login with `APP_ENV` not dev) | the message names each setting; fix and start again |
| API: `/ready` 503, endpoints 503 `SERVICE_UNAVAILABLE` | database not reachable from the API | `docker compose up -d db`; in the container the host must be `db` (compose sets it) |
| API: 403 `ACCOUNT_PENDING` for a test user | the account was created new instead of linked (e-mail not verified, or seed missing) | `python scripts\seed_dev_users.py --dbname <db>`; in Keycloak the user's e-mail must be verified |
| API: 422 `BODY_INVALID_JSON` for text with umlauts | the body was not sent as UTF-8 (Git Bash `-d '...'`, PowerShell string) | send UTF-8 bytes (docs/api.md, PowerShell) or a file |
| Python tools: every request about 2 s slower | `localhost` tries IPv6 first (Caddy listens on IPv4) | expected for https://localhost:8443 (the certificate is for "localhost"); keep it |
| API: old behaviour after a code change in Docker | the image still contains the old code | `docker compose build api; docker compose up -d api` |
| HTTP acceptance run: "the API's date is not 2026-11-02" | container started without the test clock | start it in test mode (Quote API section) |
| API 500 `INTERNAL_ERROR` with an `error_id` | an unexpected error | `docker logs freight-api 2>&1 \| Select-String <error_id>` shows the details |
| `npm ci` / `npm install`: ERESOLVE | two packages want different versions of a shared package | never `--force`; pick versions that fit (phase 10: TypeScript 5.9.3) |
| Website: `Unexpected token '<'` or blank page after an update | old cached `index.html` | reload with Ctrl+F5 (Caddy sends `index.html` with no-cache) |
| Website shows old behaviour at :8080 | the image still has the old build | `docker compose build web; docker compose up -d web` |
| Website: red banner "nicht erreichbar" | API container stopped or not healthy | `docker compose up -d api`, then "Erneut verbinden" |
| `npm run check:api` fails | the API changed after the types were generated | `npm run gen:api` (API running), commit `src/api/schema.ts` |
| E2E: "Executable doesn't exist" | browser not installed | `npm run e2e:install` |
| E2E: amounts or dates differ | stack not in test mode (clock, freight_test) | start the stack as in "Website" |
| A date is one day off | a business date went through `new Date()` / `toISOString()` | keep "YYYY-MM-DD" strings (src/lib/dates.ts); ESLint forbids toISOString |
| dbt: `password authentication failed for user "dbt_runner"` | `.env` changed | `python scripts\create_db_users.py` |
| Seed tables in a schema like `silver_ref` | macro `generate_schema_name` missing | restore `dbt_project/macros/generate_schema_name.sql` |
| `api_user`: permission denied on a dbt table | table created without the `role_transform` session role | check `SELECT tableowner FROM pg_tables WHERE schemaname = 'ref'`; must be `role_transform` |
| Umlauts shown as `?` or `Ã¼` | CSV saved by Excel, or console code page | edit CSVs in VS Code (UTF-8); console display does not affect the data |
| GeoNames download fails | proxy or firewall | open the URL in the browser and save the file to `data\raw\geonames\<date>\DE.zip` |
| GeoNames loader: "do not have 12 columns" | file format changed | check `readme.txt` in the zip; adjust the loader before loading |
| GeoNames loader: "Skipped: already loaded" | same file hash as an earlier load | expected; download a newer file to refresh |
| dbt build: tests on postcodes fail, later models SKIP | bad or unexpected source data | read the failing test's rows (`dbt show` or psql), fix the rule or document the case |
| dbt warning `not_null_postal_code_state` (1 row) | 87491 Jungholz (Austrian village, German postcode) | known, see docs/open_questions.md |
| `UnknownPostcode` for a real postcode | postcode area missing in GeoNames | check the download date; new areas appear after a refresh |
| `permission denied for table distance_cache` (DELETE) | api_user may read, insert and update, not delete | not needed: stale rows are overwritten automatically; delete as admin only to clean up |
| `ref.postal_code_source names no postcode load` | dbt models not built after a load | `.\scripts\dbt.ps1 build` |
| Mailer `unhealthy` | no round for 3 minutes: database down or the process hangs | `docker logs freight-mailer --tail 50`; `docker compose restart mailer` |
| E-mail order FAILED, `last_error` "no recipient address" | guest data anonymised, or the user has no e-mail | expected; nothing to send |
| Airflow UI login refused | password file written from `.env` at start | check `AIRFLOW_ADMIN_USER`/`_PASSWORD`, `docker compose up -d airflow-apiserver` |
| Airflow task: `permission denied` writing a folder | the folder is not mounted or owned by root | only `data/`, `docs/reports`, the backups volume are writable for jobs |
| DAG run FAILED at "gold" | a gold test failed (e.g. totals) | `python scripts\run_pipeline.py --only gold` locally shows the failing test |
| Backup restore check reports differences | rows changed between dump and count (busy system) or a broken dump | run `restore-check --force-restore` again at a quiet time; if it repeats, dump again |
| Keycloak e-mail not sent | realm SMTP not set (new Keycloak database) | `python scripts\keycloak_realm_settings.py` |

## Safety rules
- `docker compose down -v` deletes all database data. Use `reset_db.ps1` instead; it asks
  first and makes a backup.
- Backups are on the same disk as the database; copy important ones to another drive.
- `.env` and `backups\` must never be committed (both are in `.gitignore`).
