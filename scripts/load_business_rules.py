"""Load the business rules from config/*.yaml into the ref tables.

Steps:
1. read and validate config/business_rules.yaml, company.yaml and quote_terms.yaml,
2. compare them with the database and print a difference (new / changed / closed /
   removed / unchanged) for every table,
3. refuse changes to rule versions that are already in use (valid_from today or
   earlier), because old quotes must stay recalculable with their values,
4. write everything in ONE transaction and record the load in ops.load_log.

Runs as the admin user: loading rules is a deployment step like a migration; the
component users (api_user, ingest_writer, ...) cannot change ref on purpose.

Usage (from the project root, venv active):
    python scripts/load_business_rules.py --dry-run     show the difference only
    python scripts/load_business_rules.py               apply it
    python scripts/load_business_rules.py --allow-history-change
                                                        also change versions in use
"""

import argparse
import hashlib
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" importable when run as a script

from common.config import CONFIG_DIR, ConfigError  # noqa: E402
from common.db import DatabaseUnavailable, connect  # noqa: E402
from common.rules_schema import (  # noqa: E402
    BUSINESS_RULES_FILE,
    COMPANY_FILE,
    QUOTE_TERMS_FILE,
    RulesConfig,
    RulesValidationError,
    load_rules_config,
)

CONFIG_FILES = (BUSINESS_RULES_FILE, COMPANY_FILE, QUOTE_TERMS_FILE)

# Changing these never changes a price, so they may change on versions already in use
# (e.g. ASSUMPTION -> CONFIRMED).
METADATA_COLUMNS = frozenset({"value_status", "source_note", "description"})


@dataclass(frozen=True)
class TableSpec:
    table: str  # schema.table
    key: tuple[str, ...]  # primary key columns
    columns: tuple[str, ...]  # other columns written by the loader
    # Columns naming the rule a version belongs to (versioned tables, protected by
    # valid_from); () = all rows are versions of one rule; None = not versioned.
    code: tuple[str, ...] | None
    keep_removed: bool = False  # rows missing from the YAML stay (history)
    parent_rule: bool = False  # protected through its history rule version


# In write order: parents before children (deletes run in reverse order).
SPECS: tuple[TableSpec, ...] = (
    TableSpec(
        "ref.conversion_rule",
        ("rule_code", "valid_from"),
        ("value", "unit", "description", "valid_to", "value_status", "source_note"),
        ("rule_code",),
    ),
    TableSpec(
        "ref.service_type_rule",
        ("service_type", "valid_from"),
        ("max_chargeable_kg", "max_ldm", "priority", "valid_to", "value_status", "source_note"),
        ("service_type",),
    ),
    TableSpec(
        "ref.margin_policy",
        ("service_type", "valid_from"),
        (
            "min_margin_pct",
            "max_auto_quote_eur",
            "approval_role",
            "valid_to",
            "value_status",
            "source_note",
        ),
        ("service_type",),
    ),
    TableSpec(
        "ref.vat_rate",
        ("country", "valid_from"),
        ("rate", "valid_to", "value_status", "source_note"),
        ("country",),
    ),
    TableSpec(
        "ref.history_rule",
        ("rule_id",),
        (
            "lookback_months",
            "min_shipments",
            "low_percentile",
            "high_percentile",
            "compare_measure",
            "valid_from",
            "valid_to",
            "value_status",
            "source_note",
        ),
        (),
    ),
    TableSpec(
        "ref.history_weight_band",
        ("rule_id", "service_type", "band_code"),
        ("measure", "from_value", "to_value"),
        None,
        parent_rule=True,
    ),
    TableSpec(
        "ref.quote_settings",
        ("key",),
        ("value", "description", "value_status", "source_note"),
        None,
    ),
    TableSpec(
        "ref.company_profile",
        ("valid_from",),
        (
            "name",
            "street",
            "plz",
            "city",
            "country",
            "phone",
            "email",
            "website",
            "vat_id",
            "register_court",
            "register_no",
            "managing_director",
            "iban",
            "bic",
            "bank_name",
            "logo_path",
        ),
        (),
        keep_removed=True,
    ),
    TableSpec("ref.quote_terms", ("term_no", "language"), ("text",), None),
    TableSpec(
        "ref.zone_band",
        ("tariff_id", "zone", "valid_from"),
        ("km_from", "km_to", "valid_to", "value_status", "source_note"),
        ("tariff_id", "zone"),
    ),
)


@dataclass
class Change:
    kind: str  # NEW, CHANGED, CLOSED, REMOVED, UNCHANGED, KEPT
    key: tuple
    old: dict | None
    new: dict | None
    changed: tuple[str, ...] = ()
    problem: str | None = None  # set if this is a change to history


# --- what the YAML says ------------------------------------------------------------


def _setting_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def desired_rows(cfg: RulesConfig) -> dict[str, list[dict]]:
    """Turn the validated configuration into one list of rows per table."""
    br, company, terms = cfg.business_rules, cfg.company, cfg.quote_terms
    rows: dict[str, list[dict]] = {spec.table: [] for spec in SPECS}

    def meta(v) -> dict:
        return {
            "valid_from": v.valid_from,
            "valid_to": v.valid_to,
            "value_status": v.status,
            "source_note": v.source_note,
        }

    for code, rule in br.conversion_rules.items():
        for v in rule.versions:
            rows["ref.conversion_rule"].append(
                {"rule_code": code, "value": v.value, "unit": rule.unit}
                | {"description": rule.description}
                | meta(v)
            )
    for stype, rule in br.service_type_rules.items():
        for v in rule.versions:
            rows["ref.service_type_rule"].append(
                {"service_type": stype, "max_chargeable_kg": v.max_chargeable_kg}
                | {"max_ldm": v.max_ldm, "priority": v.priority}
                | meta(v)
            )
    for stype, rule in br.margin_policy.items():
        for v in rule.versions:
            rows["ref.margin_policy"].append(
                {"service_type": stype, "min_margin_pct": v.min_margin_pct}
                | {"max_auto_quote_eur": v.max_auto_quote_eur, "approval_role": v.approval_role}
                | meta(v)
            )
    for country, rule in br.vat_rates.items():
        for v in rule.versions:
            rows["ref.vat_rate"].append({"country": country, "rate": v.rate} | meta(v))
    for v in br.history_rules.versions:
        rows["ref.history_rule"].append(
            {"rule_id": v.rule_id, "lookback_months": v.lookback_months}
            | {"min_shipments": v.min_shipments, "low_percentile": v.low_percentile}
            | {"high_percentile": v.high_percentile, "compare_measure": v.compare_measure}
            | meta(v)
        )
        for stype, band_set in v.weight_bands.items():
            for band in band_set.bands:
                rows["ref.history_weight_band"].append(
                    {"rule_id": v.rule_id, "service_type": stype, "band_code": band.code}
                    | {"measure": band_set.measure, "from_value": band.from_value}
                    | {"to_value": band.to_value}
                )
    for key, setting in br.quote_settings:
        rows["ref.quote_settings"].append(
            {"key": key, "value": _setting_text(setting.value)}
            | {"description": setting.description, "value_status": setting.status}
            | {"source_note": setting.source_note}
        )
    rows["ref.company_profile"].append(
        {
            "valid_from": company.valid_from,
            "name": company.name,
            "street": company.address.street,
            "plz": company.address.postal_code,
            "city": company.address.city,
            "country": company.address.country,
            "phone": company.phone,
            "email": company.contact_email,
            "website": company.website,
            "vat_id": company.vat_id,
            "register_court": company.register_court,
            "register_no": company.register_no,
            "managing_director": company.managing_director,
            "iban": company.iban,
            "bic": company.bic,
            "bank_name": company.bank_name,
            "logo_path": company.logo_path,
        }
    )
    for term in terms.terms:
        for language in ("de", "en"):
            rows["ref.quote_terms"].append(
                {"term_no": term.term_no, "language": language, "text": getattr(term, language)}
            )
    for tariff, rule in br.zone_bands.items():
        for v in rule.versions:
            for band in v.bands:
                rows["ref.zone_band"].append(
                    {"tariff_id": tariff, "zone": band.zone, "km_from": band.km_from}
                    | {"km_to": band.km_to}
                    | meta(v)
                )
    return rows


# --- comparing with the database -----------------------------------------------------


def _table_id(table: str) -> sql.Composed:
    schema, name = table.split(".")
    return sql.Identifier(schema, name)


def current_rows(conn: psycopg.Connection, spec: TableSpec) -> list[dict]:
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in spec.key + spec.columns)
    query = sql.SQL("SELECT {} FROM {}").format(cols, _table_id(spec.table))
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query).fetchall()


def _key(spec: TableSpec, row: dict) -> tuple:
    return tuple(row[c] for c in spec.key)


def _code(spec: TableSpec, row: dict) -> tuple:
    return tuple(row[c] for c in spec.code or ())


def diff_table(
    spec: TableSpec,
    desired: list[dict],
    current: list[dict],
    today: date,
    rule_started: dict[str, bool],
) -> list[Change]:
    """Compare desired and current rows of one table and mark changes to history."""
    want = {_key(spec, r): r for r in desired}
    have = {_key(spec, r): r for r in current}
    codes_in_db = {_code(spec, r) for r in current}

    def started(row: dict) -> bool:
        if spec.parent_rule:
            return rule_started.get(row["rule_id"], False)
        return spec.code is not None and row["valid_from"] <= today

    changes: list[Change] = []
    for key in sorted(want.keys() | have.keys(), key=lambda k: tuple(str(x) for x in k)):
        new, old = want.get(key), have.get(key)
        if old is None:
            change = Change("NEW", key, None, new)
            if (
                spec.code is not None
                and _code(spec, new) in codes_in_db
                and new["valid_from"] < today
            ):
                change.problem = (
                    f"a new version starting in the past ({new['valid_from']}) would change "
                    f"values already in use; start it today ({today}) or later"
                )
            if spec.parent_rule and started(new) and new["rule_id"] in rule_started:
                change.problem = f"history rule {new['rule_id']} is in use; add a new rule version"
        elif new is None:
            if spec.keep_removed:
                change = Change("KEPT", key, old, None)
            else:
                change = Change("REMOVED", key, old, None)
                if started(old):
                    change.problem = "a version already in use would be deleted"
        else:
            changed = tuple(c for c in spec.columns if new[c] != old[c])
            if not changed:
                change = Change("UNCHANGED", key, old, new)
            else:
                closing = (
                    "valid_to" in changed
                    and old["valid_to"] is None
                    and set(changed) <= METADATA_COLUMNS | {"valid_to"}
                )
                change = Change("CLOSED" if closing else "CHANGED", key, old, new, changed)
                if started(old):
                    values = [c for c in changed if c not in METADATA_COLUMNS | {"valid_to"}]
                    if values:
                        change.problem = (
                            f"{', '.join(values)} changed on a version in use; end it and add "
                            "a new version instead"
                        )
                    elif "valid_to" in changed:
                        old_to, new_to = old["valid_to"], new["valid_to"]
                        if (old_to is not None and old_to <= today) or (
                            new_to is not None and new_to < today
                        ):
                            change.problem = (
                                "the end date would move into the past; valid_to must be "
                                f"today ({today}) or later"
                            )
        changes.append(change)
    return changes


# --- output --------------------------------------------------------------------------


def _fmt(column: str, value: Any) -> str:
    if value is None:
        return "open" if column == "valid_to" else "null"
    if isinstance(value, Decimal):
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text
    text = str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def _describe(spec: TableSpec, change: Change) -> str:
    key = " ".join(_fmt(c, v) for c, v in zip(spec.key, change.key, strict=True))
    if change.kind in ("NEW", "REMOVED", "KEPT"):
        row = change.new or change.old
        shown = [c for c in spec.columns if c not in ("description", "source_note")]
        return f"{key}: " + ", ".join(f"{c}={_fmt(c, row[c])}" for c in shown)
    parts = [f"{c}: {_fmt(c, change.old[c])} -> {_fmt(c, change.new[c])}" for c in change.changed]
    return f"{key}: " + "; ".join(parts)


# --- loading -------------------------------------------------------------------------


def config_hash(config_dir: Path) -> str:
    """SHA-256 over the three files (line endings normalised)."""
    digest = hashlib.sha256()
    for name in CONFIG_FILES:
        text = (config_dir / name).read_text(encoding="utf-8").replace("\r\n", "\n")
        digest.update(f"{name}\n{text}\n".encode())
    return digest.hexdigest()


def _apply(conn: psycopg.Connection, plan: dict[str, list[Change]]) -> int:
    written = 0
    with conn.cursor() as cur:
        for spec in reversed(SPECS):  # children first
            for ch in plan[spec.table]:
                if ch.kind == "REMOVED":
                    where = sql.SQL(" AND ").join(
                        sql.SQL("{} = %s").format(sql.Identifier(c)) for c in spec.key
                    )
                    cur.execute(
                        sql.SQL("DELETE FROM {} WHERE {}").format(_table_id(spec.table), where),
                        ch.key,
                    )
                    written += 1
        for spec in SPECS:  # parents first
            for ch in plan[spec.table]:
                if ch.kind in ("CHANGED", "CLOSED"):
                    sets = sql.SQL(", ").join(
                        sql.SQL("{} = %s").format(sql.Identifier(c)) for c in ch.changed
                    )
                    where = sql.SQL(" AND ").join(
                        sql.SQL("{} = %s").format(sql.Identifier(c)) for c in spec.key
                    )
                    cur.execute(
                        sql.SQL("UPDATE {} SET {} WHERE {}").format(
                            _table_id(spec.table), sets, where
                        ),
                        [ch.new[c] for c in ch.changed] + list(ch.key),
                    )
                    written += 1
                elif ch.kind == "NEW":
                    cols = spec.key + spec.columns
                    cur.execute(
                        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                            _table_id(spec.table),
                            sql.SQL(", ").join(sql.Identifier(c) for c in cols),
                            sql.SQL(", ").join(sql.Placeholder() for _ in cols),
                        ),
                        [ch.new[c] for c in cols],
                    )
                    written += 1
    return written


def _log(conn: psycopg.Connection, file_hash: str, status: str, rows: int, message: str) -> None:
    conn.execute(
        "INSERT INTO ops.load_log "
        "(file_name, file_hash, source_type, rows_loaded, status, message) "
        "VALUES (%s, %s, 'CONFIG', %s, %s, %s)",
        (", ".join(f"config/{n}" for n in CONFIG_FILES), file_hash, rows, status, message),
    )


def run(
    conn: psycopg.Connection,
    cfg: RulesConfig,
    file_hash: str,
    dry_run: bool = False,
    allow_history_change: bool = False,
    out: Callable[[str], None] = print,
) -> int:
    """Compare, print the difference and (unless dry_run) write it. Returns an exit code."""
    today = conn.execute("SELECT current_date").fetchone()[0]
    out(f"Today (database time zone): {today}\n")

    rule_started = {
        r["rule_id"]: r["valid_from"] <= today
        for r in current_rows(conn, next(s for s in SPECS if s.table == "ref.history_rule"))
    }
    wanted = desired_rows(cfg)
    plan: dict[str, list[Change]] = {}
    totals: dict[str, int] = {}
    for spec in SPECS:
        changes = diff_table(
            spec, wanted[spec.table], current_rows(conn, spec), today, rule_started
        )
        plan[spec.table] = changes
        counts = {k: sum(c.kind == k for c in changes) for k in ("NEW", "CHANGED", "CLOSED")}
        counts |= {k: sum(c.kind == k for c in changes) for k in ("REMOVED", "UNCHANGED", "KEPT")}
        for k, n in counts.items():
            totals[k] = totals.get(k, 0) + n
        summary = "  ".join(f"{k.lower()} {n}" for k, n in counts.items() if n or k != "KEPT")
        out(f"{spec.table:<26} {summary}")
        for ch in changes:
            if ch.kind not in ("UNCHANGED",):
                flag = "  !! " if ch.problem else "     "
                out(f"{flag}{ch.kind:<8} {_describe(spec, ch)}")
                if ch.problem:
                    out(f"          -> {ch.problem}")

    pending = sum(totals[k] for k in ("NEW", "CHANGED", "CLOSED", "REMOVED"))
    out(
        f"\nTotal: {totals['NEW']} new, {totals['CHANGED']} changed, {totals['CLOSED']} closed, "
        f"{totals['REMOVED']} removed, {totals['UNCHANGED']} unchanged"
    )
    problems = [ch for changes in plan.values() for ch in changes if ch.problem]
    if problems and not allow_history_change:
        out(
            f"\nREFUSED: {len(problems)} change(s) to rule versions already in use (marked !!).\n"
            "Quotes store their price date and must stay recalculable with the values valid\n"
            "on that date. Instead of changing a version in use: set its valid_to to the first\n"
            "day of the new value (today or later) and add a new version from that day.\n"
            "Only for a real correction: --allow-history-change. Nothing was written."
        )
        return 1
    if problems:
        out(f"\nWARNING: {len(problems)} change(s) to history allowed by --allow-history-change.")
    if dry_run:
        out("\nDry run: nothing was written.")
        return 0

    with conn.transaction():
        written = _apply(conn, plan)
        status = "SUCCESS" if pending else "SKIPPED_DUPLICATE"
        message = "no changes" if not pending else f"{pending} row(s) written"
        if problems:
            message += f"; {len(problems)} history change(s) allowed"
        _log(conn, file_hash, status, written, message)
        if written:
            # Rules changed: a new reference build id makes the quote API reload (decision 99).
            conn.execute(
                "UPDATE ref.build_info SET build_id = 'rules-' || to_char(now(), "
                "'YYYYMMDD\"T\"HH24MISSUS'), built_at = now(), run_id = NULL"
            )
    out(f"\nWritten in one transaction: {written} row(s). Logged in ops.load_log as {status}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the business rules into the ref tables.")
    parser.add_argument("--dry-run", action="store_true", help="show the difference only")
    parser.add_argument(
        "--allow-history-change",
        action="store_true",
        help="also change or delete rule versions already in use (corrections only)",
    )
    parser.add_argument("--config-dir", type=Path, default=CONFIG_DIR, help="config folder")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)

    try:
        cfg = load_rules_config(args.config_dir)
    except RulesValidationError as exc:
        print("The configuration files are invalid; nothing was loaded:", file=sys.stderr)
        for line in exc.errors:
            print(f"  - {line}", file=sys.stderr)
        return 1
    file_hash = config_hash(args.config_dir)
    print(f"Configuration valid: {', '.join(CONFIG_FILES)} (hash {file_hash[:12]}...)")

    try:
        with connect(autocommit=True) as conn:
            try:
                return run(conn, cfg, file_hash, args.dry_run, args.allow_history_change)
            except psycopg.Error as exc:
                with conn.transaction():
                    _log(conn, file_hash, "FAILED", 0, str(exc)[:500])
                print(f"ERROR: the load failed and was rolled back: {exc}", file=sys.stderr)
                return 1
    except (ConfigError, DatabaseUnavailable) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
