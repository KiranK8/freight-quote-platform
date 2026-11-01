# Database diagram (ERD)

`database_erd.html` is an interactive entity-relationship diagram of the database
`freight`: every table and view of the schemas `ops`, `bronze`, `silver`, `ref`, `app`,
`quote` and `gold`, with columns, keys and joins. It is a single file that works offline.
Open it in a browser (double-click).

`ref_erd.html` is the same diagram for the schema `ref` only (47 tables). Each subject
(customers, price lists, geography, ...) gets its own lane. Joins to tables of other
schemas, e.g. `quote.rfq.customer_id -> ref.customer`, are not drawn there; the side
panel of each table lists them under "Joins outside ref".

## What it shows

- **Layers left to right:** ops, bronze, silver, ref, app + quote, gold. Inside a layer
  the tables are grouped by subject (customers, price lists, geography, ...).
- **Lines** run from the referencing column (foreign key side) to the referenced key, at
  the height of the two columns. Line style tells where the join comes from:
  - solid: foreign key enforced by PostgreSQL
  - dashed: dbt `relationships` test
  - dotted: documented join in [joins.yaml](joins.yaml) (dbt tables have no foreign
    keys because dbt rebuilds them, see decision 11)
  - dash-dot: range join (a value between two columns, e.g. the diesel floater band)
  - load audit joins (`load_id`, `extraction_id`) are hidden by default
- **Click** a table, a column or a line: its joins turn orange and flow from the
  foreign key column to the key column, the other tables fade, and the side panel shows
  the join SQL to copy. The **Join path** tab finds the shortest chain of joins between
  two tables and writes the SQL.
- **View** menu: compact analysis views, e.g. "Quote star" (quote with its dimensions).

## Rebuild after schema changes

The file is built from the live database, the dbt manifest and `joins.yaml`:

```powershell
.\scripts\dbt.ps1 parse                 # refresh dbt_project/target/manifest.json
python scripts\generate_erd.py --check  # validate only
python scripts\generate_erd.py          # write docs/erd/database_erd.html
python scripts\generate_erd.py --schema ref   # write docs/erd/ref_erd.html
```

`--schema` works for every schema (`ops`, `bronze`, `silver`, `ref`, `app`, `quote`,
`gold`) and writes `docs/erd/<schema>_erd.html`. The lane order of a single-schema
diagram is set under `schema_views` in `joins.yaml`; without an entry the subject groups
are drawn in the order of `groups`.

Rebuild after every migration or new dbt model. The `gold` layer is still empty: its
tables come in phase 12 and appear after the next rebuild (names starting with `fct_`
or `dim_` get the role fact or dimension automatically).

## Adding a join or a table

Edit [joins.yaml](joins.yaml): add the table to a subject group, and add joins between
tables that have no foreign key. The script stops with an error if a table or column in
the file does not exist; `pytest -m db tests/integration/test_erd.py` checks the same.

Moved tables are remembered per browser (local storage); **Reset layout** forgets them.
