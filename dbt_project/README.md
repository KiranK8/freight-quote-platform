# dbt_project

dbt Core project `freight_platform`. dbt connects as `dbt_runner` (sessions run as
`role_transform`); connection values come from `.env` through `scripts\dbt.ps1`.

```powershell
.\scripts\dbt.ps1 debug      # check installation, profile and connection
.\scripts\dbt.ps1 seed       # load the CSV lists in seeds/ into schema ref
.\scripts\dbt.ps1 test       # run the data tests
```

- `profiles.yml`: connection profile, no secrets (values from environment variables)
- `macros/generate_schema_name.sql`: models and seeds land exactly in the schema they name
- Phase 3: seeds in `seeds/` (reference lists in `ref`)
- Phase 6: models for `silver` and `ref`
- Phase 12: `gold` reporting models
