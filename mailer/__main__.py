"""Run the mailer: python -m mailer (every MAILER_INTERVAL_SECONDS) or --once."""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import psycopg

from mailer.config import MailerSettings
from mailer.send import send_due, today_for
from quote_api.config import load_settings

log = logging.getLogger("mailer")
# touched after every round; the container health check looks at its age
HEARTBEAT = Path("/tmp/mailer-heartbeat")


def run_once(mail: MailerSettings) -> dict[str, int]:
    api = load_settings()
    with psycopg.connect(
        api.conninfo.replace("application_name=quote_api", "application_name=mailer"),
        autocommit=True,
    ) as conn:
        return send_due(conn, mail, api, today_for(api))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send the e-mail orders of ops.email_outbox.")
    parser.add_argument("--once", action="store_true", help="one round, then stop")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("weasyprint").setLevel(logging.WARNING)  # PDF steps are noise here
    logging.getLogger("fontTools").setLevel(logging.WARNING)
    mail = MailerSettings()
    while True:
        try:
            counts = run_once(mail)
            if any(counts.values()):
                log.info("round: %s", counts)
        except psycopg.OperationalError as exc:
            log.warning("database not reachable (%s), next round later", type(exc).__name__)
        HEARTBEAT.touch()
        if args.once:
            return 0
        time.sleep(mail.mailer_interval_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
