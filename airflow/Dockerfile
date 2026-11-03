# Airflow for the scheduled jobs (phase 12). Build: docker compose build airflow-init
#
# Two Python environments in one image, so Airflow's packages and ours never clash:
#   - Airflow's own (the base image): scheduler, API server, DAG processor
#   - /opt/project-venv: our pinned requirements.txt; every DAG task runs our code with it
#     (python -m jobs.*, scripts/*.py, dbt), exactly as on a developer computer
# The project code is copied into /opt/project; data/ is mounted at run time.

FROM apache/airflow:3.3.2-python3.12

USER root
# pg_dump/pg_restore of the server's major version (16) for the backup job; the base
# image already has the PostgreSQL apt repository (its own client is newer).
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

# the project's virtual environment, the backups volume and the UI password file
RUN python -m venv /opt/project-venv \
    && mkdir -p /backups /opt/airflow/auth \
    && chown -R airflow: /opt/project-venv /backups /opt/airflow/auth
USER airflow
COPY requirements.txt /opt/project/requirements.txt
RUN /opt/project-venv/bin/pip install --no-cache-dir -r /opt/project/requirements.txt

# project code (data/ and the DAGs are mounted, see docker-compose.yml)
COPY --chown=airflow:root common/ /opt/project/common/
COPY --chown=airflow:root pricing_engine/ /opt/project/pricing_engine/
COPY --chown=airflow:root quote_api/ /opt/project/quote_api/
COPY --chown=airflow:root ingestion/ /opt/project/ingestion/
COPY --chown=airflow:root jobs/ /opt/project/jobs/
COPY --chown=airflow:root scripts/ /opt/project/scripts/
COPY --chown=airflow:root config/ /opt/project/config/
COPY --chown=airflow:root dbt_project/ /opt/project/dbt_project/
COPY --chown=airflow:root airflow/write_auth.py /opt/airflow/write_auth.py

ENV PROJECT_ROOT=/opt/project \
    PROJECT_PYTHON=/opt/project-venv/bin/python \
    PYTHONPATH=/opt/project \
    PG_BIN=/usr/lib/postgresql/16/bin \
    BACKUP_DIR=/backups \
    TZ=Europe/Berlin
