"""Write the Airflow UI login from .env (AIRFLOW_ADMIN_USER / AIRFLOW_ADMIN_PASSWORD) into
the password file of Airflow's simple auth manager, before the API server starts. The file
lives inside the container only; the password is never printed."""

import json
import os
from pathlib import Path

target = Path(os.environ["AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE"])
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(
    json.dumps({os.environ["AIRFLOW_ADMIN_USER"]: os.environ["AIRFLOW_ADMIN_PASSWORD"]}),
    encoding="utf-8",
)
target.chmod(0o600)
print(f"Airflow login written for {os.environ['AIRFLOW_ADMIN_USER']}")
