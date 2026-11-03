"""Scheduled jobs (phase 12). Each module runs on its own (`python -m jobs.<name>`) and is
called by an Airflow DAG (airflow/dags/); the logic lives here, so it can be tested and run
by hand without Airflow. See docs/runbook.md, "Airflow".
"""
