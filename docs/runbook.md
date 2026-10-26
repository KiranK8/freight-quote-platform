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
| dbt documentation | `.\scripts\dbt.ps1 docs generate`, `.\scripts\dbt.ps1 docs serve --port 8080 --host 127.0.0.1` (stop with Ctrl+C) |

Changing a rule: [how_to_change_a_rule.md](how_to_change_a_rule.md).

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `error during connect` from any docker command | Docker Desktop not running | Start Docker Desktop, wait for "Engine running" |
| `port is already allocated` on start | another PostgreSQL uses the port | set `POSTGRES_PORT=5433` in `.env`, `docker compose up -d`, use 5433 in DBeaver |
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
| dbt: `password authentication failed for user "dbt_runner"` | `.env` changed | `python scripts\create_db_users.py` |
| Seed tables in a schema like `silver_ref` | macro `generate_schema_name` missing | restore `dbt_project/macros/generate_schema_name.sql` |
| `api_user`: permission denied on a dbt table | table created without the `role_transform` session role | check `SELECT tableowner FROM pg_tables WHERE schemaname = 'ref'`; must be `role_transform` |
| Umlauts shown as `?` or `Ã¼` | CSV saved by Excel, or console code page | edit CSVs in VS Code (UTF-8); console display does not affect the data |

## Safety rules
- `docker compose down -v` deletes all database data. Use `reset_db.ps1` instead; it asks
  first and makes a backup.
- Backups are on the same disk as the database; copy important ones to another drive.
- `.env` and `backups\` must never be committed (both are in `.gitignore`).
