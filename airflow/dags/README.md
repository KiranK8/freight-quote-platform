# airflow/dags

| File | DAG | Schedule |
|---|---|---|
| `reference_data_nightly.py` | load, extract, dbt silver+ref, review queue, gold, freshness, reconciliation, morning summary | 02:00 |
| `quote_maintenance.py` | expire quotes, remind analysts | hourly |
| `database_backup.py` | dumps (7 daily, 4 weekly), Sunday restore check | 03:00 |
| `yearly_price_check.py` | next year's prices complete? | 07:00 in November and on 1 December |
| `guest_data_retention.py` | anonymise old guest contact data | Mondays 04:00 |
| `postcode_refresh.py` | download and load GeoNames, rebuild postcodes | by hand |
| `freight_common.py` | shared defaults (retries, failure e-mail, Europe/Berlin) - not a DAG | |
