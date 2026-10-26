"""Database connection helper.

All connection settings come from .env via common.config. By default the admin user
(POSTGRES_USER) is used; scripts and tests can pass another user and password.
"""

import psycopg

from common.config import load_env


class DatabaseUnavailable(Exception):
    """Raised when the database cannot be reached."""


def connect(
    user: str | None = None,
    password: str | None = None,
    dbname: str | None = None,
    autocommit: bool = False,
) -> psycopg.Connection:
    """Open a connection to the project database.

    user / password default to the admin user from .env; dbname defaults to
    POSTGRES_DB. Raises DatabaseUnavailable with a hint if the server is not reachable.
    """
    env = load_env()
    try:
        return psycopg.connect(
            host=env["POSTGRES_HOST"],
            port=int(env["POSTGRES_PORT"]),
            dbname=dbname or env["POSTGRES_DB"],
            user=user or env["POSTGRES_USER"],
            password=password if password is not None else env["POSTGRES_PASSWORD"],
            autocommit=autocommit,
            connect_timeout=5,
            application_name="freight-quote-platform",
        )
    except psycopg.OperationalError as exc:
        raise DatabaseUnavailable(
            f"Cannot connect to PostgreSQL at {env['POSTGRES_HOST']}:{env['POSTGRES_PORT']} "
            f"(database {dbname or env['POSTGRES_DB']}).\n"
            "Is the container running? Check with: docker compose ps\n"
            f"Details: {exc}"
        ) from exc
