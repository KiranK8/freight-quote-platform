# airflow

Scheduled jobs of the platform (phase 12): Airflow 3.3.2 with the LocalExecutor, in the
compose profile `ops`.

- `Dockerfile` - Airflow plus the project code and its own Python environment
  (`/opt/project-venv`); `Dockerfile.dockerignore` keeps the build context small
- `write_auth.py` - writes the UI login from `.env` at the start of the API server
- `dags/` - the six DAGs (only WHEN and in WHICH ORDER; every task runs our own code:
  `scripts/run_pipeline.py`, `python -m jobs.<name>`)

Operation: [docs/runbook.md](../docs/runbook.md), "Airflow". Tests: `pytest -m airflow`.
