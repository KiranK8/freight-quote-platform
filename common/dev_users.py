"""The development and test accounts, in one place (phase 11).

Used by three tools so that they always agree:
  scripts/seed_dev_users.py     the accounts in app.web_user (dev and test database)
  scripts/keycloak_dev_import.py the same people as Keycloak users of the dev realm import
  tests (tests/api/tokens.py)    tokens for them, signed with a test key

Keycloak users are linked to their app.web_user row at the first login by the verified
e-mail (quote_api/auth.py). The "pending" person has NO row here: the first login creates
it as PENDING, with customer 4711 suggested by its e-mail domain (CUSTOMER_DOMAINS).
Names are invented; e-mail addresses end in .example (reserved, never deliverable).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class DevUser:
    user_id: str  # app.web_user.user_id
    username: str  # Keycloak login name
    email: str
    name: str
    customer_id: str | None
    role: str  # CUSTOMER, ANALYST, ADMIN
    status: str  # ACTIVE, BLOCKED; PENDING users are not seeded

    @property
    def realm_roles(self) -> list[str]:
        return [self.role.lower()]

    @property
    def first_last(self) -> tuple[str, str]:
        first, _, last = self.name.partition(" ")
        return first, last


USERS = [
    DevUser(
        "dev-customer-4711",
        "kunde4711",
        "einkauf.4711@kunde.example",
        "Lena Brandt",
        "4711",
        "CUSTOMER",
        "ACTIVE",
    ),
    DevUser(
        "dev-customer-2250",
        "kunde2250",
        "versand.2250@kunde.example",
        "Tobias Rehm",
        "2250",
        "CUSTOMER",
        "ACTIVE",
    ),
    DevUser(
        "dev-customer-blocked",
        "gesperrt4711",
        "gesperrt.4711@kunde.example",
        "Jana Wilde",
        "4711",
        "CUSTOMER",
        "BLOCKED",
    ),
    DevUser(
        "dev-analyst",
        "analyst",
        "analyst@intern.example",
        "Malte Sommer",
        None,
        "ANALYST",
        "ACTIVE",
    ),
    DevUser("dev-admin", "admin", "admin@intern.example", "Svenja Kroll", None, "ADMIN", "ACTIVE"),
]

# Logs in for the first time during the tests: no app.web_user row, becomes PENDING.
PENDING = DevUser(
    "", "neukunde", "neu.einkauf@maschinenbau-4711.example", "Paul Reiter", None, "CUSTOMER", ""
)

# E-mail domains whose new users are suggested for a customer (app.customer_domain).
CUSTOMER_DOMAINS = {"maschinenbau-4711.example": "4711"}


def acceptance_customers() -> list[str]:
    """Customer numbers used by the acceptance cases and flows."""
    found: set[str] = set()
    for path in [ROOT / "tests" / "acceptance" / "cases.yaml"] + sorted(
        (ROOT / "tests" / "acceptance" / "flows").glob("*.yaml")
    ):
        found |= set(re.findall(r'customer_id:\s*"(\d+)"', path.read_text(encoding="utf-8")))
    return sorted(found)


def users(with_acceptance: bool = True) -> list[DevUser]:
    rows = list(USERS)
    if with_acceptance:
        have = {u.user_id for u in rows}
        for no in acceptance_customers():
            if f"dev-customer-{no}" not in have:
                rows.append(
                    DevUser(
                        f"dev-customer-{no}",
                        f"kunde{no}",
                        f"test.{no}@kunde.example",
                        f"Testkunde {no}",
                        no,
                        "CUSTOMER",
                        "ACTIVE",
                    )
                )
    return rows


def by_id(user_id: str) -> DevUser:
    for user in users():
        if user.user_id == user_id:
            return user
    raise KeyError(user_id)
