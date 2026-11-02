# scripts

Helper scripts for local development (PowerShell and Python), for example
environment checks.

- Phase 1: `check_env.ps1`
- Later phases add setup and maintenance scripts as needed
- `generate_erd.py` (with `erd_template.html`): builds the interactive database diagram
  `docs/erd/database_erd.html` from the live catalog, the dbt manifest and
  `docs/erd/joins.yaml` (see [docs/erd/README.md](../docs/erd/README.md))
- `make_germany_outline.py`: writes the Germany outline of the website's route map
  (`web/src/graphics/germanyOutline.ts`) from a local Natural Earth countries GeoJSON
  (public domain); run again only to change the simplification
