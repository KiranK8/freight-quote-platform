# Phase 2 study notes: database foundation

## The big picture
Phase 2 built the empty warehouse: a PostgreSQL database in Docker with seven schemas,
31 tables with rules, four groups of permissions and four login users. No business data
yet. Later phases fill it (phases 3-6) and use it (phases 7-12).

## Concepts in simple words
| Concept | Meaning |
|---|---|
| PostgreSQL | A database server: stores data in tables and answers SQL questions; many programs can use it at the same time. |
| Docker image / container / volume | Image = ready-made package (`postgres:16.15-bookworm`). Container = a running copy of it (`freight-db`). Volume = Docker-managed storage that keeps the data when the container is removed (`freight_pgdata`). |
| Pinning | Naming an exact version (`16.15`) so every start uses the same software. |
| Port binding `127.0.0.1:5432` | Only programs on this computer can connect; the network cannot. |
| Healthcheck | Docker asks the database every few seconds "are you ready?" (`pg_isready`). |
| Schema | A folder of tables inside the database (`quote.rfq` = table `rfq` in schema `quote`). |
| Role / login user | Group roles hold permissions and cannot log in; login users log in and inherit one group role. |
| Least privilege | Each component gets only the rights it needs. |
| Migration | A numbered SQL file that changes the structure; applied once, in order, recorded with a checksum; never edited afterwards. |
| Transaction | Changes that succeed or fail together (`BEGIN` ... `COMMIT` or `ROLLBACK`). |
| Constraint | A rule the database enforces: `NOT NULL`, `CHECK`, `PRIMARY KEY`, `UNIQUE`, `FOREIGN KEY`. |
| Index | A lookup structure that finds rows fast without reading the whole table. |
| Grain | What exactly one row means, e.g. "one line of one quote version". |
| Sequence | A counter that never hands out the same number twice; numbers are not returned on rollback, so gaps are normal. |
| Trigger | A function the database runs automatically, e.g. setting `updated_at` on every update. |
| `COMMENT ON` | A description stored on a table or column; DBeaver and psql show it. |
| Default privileges | Permissions that tables created later receive automatically. |
| Half-open validity period | `[valid_from, valid_to)`: start day included, end day excluded; "valid until 31.12.2026" becomes `valid_to = 2027-01-01`. |
| Integration test | A test that uses the real running database; every test rolls back its changes. |
| pg_dump / pg_restore | Backup one database to a file / read it back into a database. |

## What each schema is for
| Schema | Content | Owner |
|---|---|---|
| `ops` | migration history, load audit, review queue, watermarks, run summaries | migrations |
| `bronze` | raw data exactly as received, all text, append-only | migrations |
| `silver` | cleaned and typed data | dbt models (phase 6) |
| `ref` | reference data and business rules; settings tables by migrations, the rest by dbt | migrations, dbt seeds, dbt models |
| `quote` | requests, quotes, quote lines, events, outcomes | migrations |
| `app` | website users, customer domains, saved addresses | migrations |
| `gold` | reporting tables for Power BI | dbt models (phase 12) |

## The table ownership rule
Every table has exactly one owner, the only tool that creates and changes it:
- **SQL migrations** own all of `bronze`, `ops`, `quote`, `app` and the Python-filled
  `ref` tables (company_profile, conversion_rule, margin_policy, vat_rate,
  quote_settings, quote_terms, distance_cache).
- **dbt seeds** (phases 3-4) own small fixed lists in `ref` (charge_type, charge_alias,
  packaging_type, service_level, depot, tariff_zone_map).
- **dbt models** own all of `silver` and the remaining `ref` tables (phase 6) and all
  of `gold` (phase 12).
- Migration-owned tables have **no foreign keys into dbt-owned tables**, because dbt
  drops and rebuilds its tables. Such ids are stored as values and checked in code.

## Who may do what
| Login user | Group role | Allowed | Not allowed |
|---|---|---|---|
| `ingest_writer` | `role_ingest` | insert and read bronze, write `ops.load_log` | update or delete bronze |
| `dbt_runner` | `role_transform` | read bronze and ref, build silver, ref, gold | read quote and app |
| `api_user` | `role_api` | read ref, read and write quote and app, insert raw requests and review items | write ref, delete quotes |
| `report_reader` | `role_report` | read gold | everything else |

## Commands used
| Command | What it does |
|---|---|
| `docker ps -a` / `docker volume ls` | list all containers / volumes |
| `docker volume rm <name>` | delete a volume and all its data |
| `Get-NetTCPConnection -LocalPort 5432` | check whether a program uses port 5432 |
| `docker compose up -d` | create and start the container in the background |
| `docker compose ps` / `logs db` | status / log output |
| `docker compose stop` / `start` | stop / start, data kept |
| `docker compose down` | remove container, data kept |
| `docker compose down -v` | remove container AND volume: all data lost |
| `docker compose config --quiet` | check the compose file and `.env` values |
| `docker exec -it freight-db psql -U <admin> -d freight` | open the SQL console in the container |
| `docker cp` | copy files between container and Windows |
| `createdb` / `dropdb` | create / delete a database (inside the container) |
| `python scripts\migrate.py [--status] [--dry-run]` | apply / list / preview migrations |
| `python scripts\create_db_users.py` | create or update the login users |
| `pytest -m db -v` / `-rs` | run database tests / show skip reasons |
| `.\scripts\backup_db.ps1` | backup to `backups\` |
| `.\scripts\restore_db.ps1` | restore test into a separate database |
| `.\scripts\reset_db.ps1` | delete and rebuild the database (asks for RESET) |
| psql `\dn+`, `\dt+`, `\d+`, `\du`, `\q` | schemas, tables, one table, roles, quit |

## Common errors and fixes
| Error | Fix |
|---|---|
| `Cannot connect to PostgreSQL at 127.0.0.1:5432` | `docker compose up -d` |
| Each connection takes about 10 seconds | use `127.0.0.1` instead of `localhost` |
| `password authentication failed` | copy the password from `.env` again; for non-admin users run `create_db_users.py` |
| `permission denied for schema quote` as report_reader | correct behaviour: reporting reads gold only |
| `new row violates check constraint` | the data breaks a rule (e.g. PLZ not 5 digits); fix the data, not the rule |
| `violates foreign key constraint` | the parent row (e.g. the quote) does not exist yet; insert it first |
| `migrate.py`: file changed after it was applied | restore the file; put the change into a new migration |
| `current transaction is aborted` | `ROLLBACK;` and start again |
| Windows PowerShell 5.1 passes `"` inside native arguments wrongly | use single quotes inside `sh -c '...'` |

## 10 questions to answer about phase 2
1. Why does the database container listen only on `127.0.0.1`?
2. What is the difference between `docker compose down` and `docker compose down -v`?
3. Why do we use our own migration runner instead of the container's init folder?
4. What happens when an applied migration file is edited, and what should you do instead?
5. What is the table ownership rule, and why are there no foreign keys from quote tables into dbt-owned tables?
6. What is the difference between a group role and a login user, and which user may read which schema?
7. Why are status columns `text` with a `CHECK` list instead of `ENUM` types?
8. What does `[valid_from, valid_to)` mean, and how is "valid until 31.12.2026" stored?
9. What does `ROLLBACK` undo, and why does the quote number sequence still have a gap afterwards?
10. Why is a backup only trustworthy after a restore test, and what does `restore_db.ps1` compare?
