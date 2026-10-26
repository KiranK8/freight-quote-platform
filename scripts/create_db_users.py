"""Create or update the database login users.

Each component logs in with its own user, which inherits exactly one group role
(the group roles and their privileges come from migration V002):

    ingest_writer -> role_ingest      password INGEST_PASSWORD
    dbt_runner    -> role_transform   password DBT_PASSWORD
    api_user      -> role_api         password API_PASSWORD
    report_reader -> role_report      password REPORT_PASSWORD

Passwords come from .env. Safe to run again: existing users get their password and
settings updated. Run after scripts/migrate.py.

Usage (from the project root, venv active):
    python scripts/create_db_users.py
"""

import sys
from pathlib import Path

import psycopg
from psycopg import sql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" importable when run as a script

from common.config import ConfigError, load_env  # noqa: E402
from common.db import DatabaseUnavailable, connect  # noqa: E402

# (login user, group role, .env key of the password)
USERS = [
    ("ingest_writer", "role_ingest", "INGEST_PASSWORD"),
    ("dbt_runner", "role_transform", "DBT_PASSWORD"),
    ("api_user", "role_api", "API_PASSWORD"),
    ("report_reader", "role_report", "REPORT_PASSWORD"),
]


def role_exists(cur: psycopg.Cursor, name: str) -> bool:
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    return cur.fetchone() is not None


def main() -> int:
    sys.stdout.reconfigure(line_buffering=True)
    try:
        env = load_env()
        with connect(autocommit=True) as conn, conn.cursor() as cur:
            missing = [group for _, group, _ in USERS if not role_exists(cur, group)]
            if missing:
                raise ConfigError(
                    f"Group roles missing: {', '.join(missing)}. Run scripts/migrate.py first."
                )
            for user, group, key in USERS:
                action = "updated" if role_exists(cur, user) else "created"
                verb = "ALTER" if action == "updated" else "CREATE"
                # Role statements cannot take bind parameters; sql.Literal quotes safely.
                cur.execute(
                    sql.SQL(
                        "{} ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                        "INHERIT NOREPLICATION PASSWORD {}"
                    ).format(sql.SQL(verb), sql.Identifier(user), sql.Literal(env[key]))
                )
                cur.execute(
                    sql.SQL("GRANT {} TO {}").format(sql.Identifier(group), sql.Identifier(user))
                )
                print(f"{user:<14} {action:<8} member of {group}")

            # dbt objects must belong to role_transform, so that the default privileges
            # from V002 apply to them: every dbt_runner session switches to that role.
            cur.execute("ALTER ROLE dbt_runner SET role = 'role_transform'")
            print("dbt_runner     sessions run as role_transform")

        # Prove that every user can log in with the password from .env.
        print("\nLogin check:")
        for user, _, key in USERS:
            with connect(user=user, password=env[key]) as conn:
                current = conn.execute("SELECT current_user").fetchone()[0]
            print(f"{user:<14} login ok (acting as {current})")
        return 0
    except (ConfigError, DatabaseUnavailable, psycopg.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
