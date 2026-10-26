# sql/migrations

Versioned database migrations, applied by `scripts/migrate.py` and recorded in
`ops.schema_migration`.

- File name: `V###__lower_case_name.sql`, e.g. `V007__quote_tables.sql`
- Each file runs in its own transaction; do not write `BEGIN` / `COMMIT` in the file.
- **Never edit a file after it has been applied.** Put every change into a new file
  with the next number. The runner refuses to run if an applied file was changed.

```powershell
python scripts/migrate.py --status    # applied and pending files
python scripts/migrate.py --dry-run   # what would run, without changes
python scripts/migrate.py             # apply pending files
```

- Phase 2: schemas, roles, ops, bronze, ref settings, app and quote tables, indexes
