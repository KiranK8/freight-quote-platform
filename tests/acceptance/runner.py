"""Acceptance runner: plays the cases, the invalid set and the flows through a driver.

EngineDriver  contract check -> mapping -> engine -> store -> answer, in-process
              (common.contracts.service.submit), each case in a transaction that is rolled
              back: no test quote stays in the database
HttpDriver    phase 9: the same cases over HTTP against the quote API, as the website will
              send them (login headers, JSON). Two modes:
                in-process  FastAPI TestClient on freight_test, every case in a
                            transaction that is rolled back
                container   a running API (--base-url), e.g. the Docker container on
                            freight_test with API_FIXED_TODAY=2026-11-02; requests are
                            committed there (a second run answers with replays)
              HTTP 201 Created counts as the contract's success status 200; the analyst
              view comes from GET /api/v1/analyst/requests/{request_id}.

For every case the analyst view is compared with tests/acceptance/expected/quote_expected.csv
(status, price source, service type, zone, km, chargeable kg, history, every line, net,
VAT, gross, margin, reasons, warnings, review item), and the customer answer is checked to
contain no cost, margin, history or reason codes.

Usage (venv active, database running):
    python -m tests.acceptance.runner                  run and print a summary
    python -m tests.acceptance.runner --report         also write the report
                                                       (docs/reports/phase-08-acceptance.md)
    python -m tests.acceptance.runner --write-baseline write the BASELINE rows from the engine
                                                       (only after reviewing them, step 9)
    python -m tests.acceptance.runner --driver http-inprocess   HTTP, in-process
    python -m tests.acceptance.runner --driver http --base-url https://localhost:8443
                                                       HTTP against a running API
                                                       (reads its database, default
                                                       freight_test, for the stored-row checks)
pytest: pytest -m acceptance
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

import yaml

from common.contracts.mapping import to_analyst_view
from common.contracts.messages import AuthContext
from common.contracts.service import submit
from pricing_engine import store
from pricing_engine.geo import connect_api

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXPECTED = HERE / "expected" / "quote_expected.csv"
REPORT = ROOT / "docs" / "reports" / "phase-08-acceptance.md"
HTTP_REPORT = ROOT / "docs" / "reports" / "phase-09-acceptance-http.md"
TEST_DB = "freight_test"
REASON_CODES = {
    "MARGIN_BELOW_FLOOR",
    "GROSS_ABOVE_AUTO_LIMIT",
    "HISTORY_BELOW",
    "HISTORY_ABOVE",
    "HISTORY_FALLBACK",
    "AUTO_QUOTE_DISABLED",
    "POSTCODE_REVIEW_REQUIRED",
    "POSTCODE_PLZ2_CENTROID",
    "POSTCODE_PLZ3_NEAR_ZONE_EDGE",
    "ON_REQUEST_PRICE",
    "REFERENCE_DATA_MISSING",
    "OUT_OF_SCOPE",
    "OVER_TRUCK_CAPACITY",
    "MULTIPLE_TARIFFS",
    "NO_TARIFF_NO_HISTORY",
    "CUSTOMER_INACTIVE",
}
FORBIDDEN_KEYS = {
    "cost_eur",
    "margin_pct",
    "history",
    "decision_reasons",
    "unpriced_reasons",
    "trace_summary",
    "price_source",
    "contract_id",
    "tariff_id",
}
COMPARED = [
    "request_status",
    "status",
    "price_source",
    "service_type",
    "vehicle",
    "zone",
    "road_km",
    "chargeable_kg",
    "history_scope",
    "history_verdict",
    "lines",
    "net",
    "vat",
    "gross",
    "margin_pct",
    "decision_reasons",
    "warnings",
    "review_item",
]


def load_cases() -> dict:
    return yaml.safe_load((HERE / "cases.yaml").read_text(encoding="utf-8"))


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def auth_of(spec: dict) -> AuthContext:
    if spec["kind"] == "GUEST":
        return AuthContext(kind="GUEST")
    # No web user: the EngineDriver prices as the engine does without a login (the customer
    # number is the contact); the HttpDriver logs in as dev-customer-<no> (phase 9).
    return AuthContext(kind=spec["kind"], role="CUSTOMER", customer_id=spec.get("customer_id"))


# --- drivers --------------------------------------------------------------------------------


@dataclass
class Reply:
    http_status: int
    customer: dict  # what the customer / guest receives (JSON)
    analyst: dict | None  # analyst view of the same request (JSON), None for errors


class Driver(Protocol):
    def session(self) -> Any: ...
    def submit(self, body: dict, auth: AuthContext, clock: date) -> Reply: ...
    def open_guest_link(self, token: str) -> bool: ...
    def rfq(self, request_id: str) -> dict | None: ...
    def row_counts(self) -> dict[str, int]: ...


class EngineDriver:
    """In-process driver: the same code path the API will use (common.contracts.service)."""

    def __init__(self, adjust: Callable | None = None):
        self.adjust = adjust
        self.conn = None

    @contextmanager
    def session(self) -> Iterator[EngineDriver]:
        with connect_api() as conn:
            self.conn = conn
            try:
                with conn.transaction(force_rollback=True):
                    yield self
            finally:
                self.conn = None

    def submit(self, body: dict, auth: AuthContext, clock: date) -> Reply:
        out = submit(self.conn, body, auth, clock, adjust=self.adjust)
        customer = json.loads(out.response.model_dump_json())
        analyst = None
        if out.result is not None and out.http_status == 200:
            analyst = json.loads(
                to_analyst_view(out.result, out.saved, out.defaults).model_dump_json()
            )
        return Reply(out.http_status, customer, analyst)

    def open_guest_link(self, token: str) -> bool:
        return store.request_for_token(self.conn, token) is not None

    def rfq(self, request_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT status, input_errors FROM quote.rfq WHERE request_id = %s", (request_id,)
        ).fetchone()
        return {"status": row[0], "input_errors": [e["code"] for e in row[1]]} if row else None

    def row_counts(self) -> dict[str, int]:
        return {
            t: self.conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in (
                "quote.rfq",
                "quote.rfq_line",
                "quote.quote",
                "quote.quote_line",
                "quote.quote_event",
            )
        }


class HttpDriver(EngineDriver):
    """The body goes to POST /api/v1/quotes as the case's customer (account
    dev-customer-<no>) or as a guest; the analyst view is read as dev-analyst. Logins:
    in-process with tokens signed by the test key (tests/api/tokens.py), against the
    running stack (https://localhost:8443) with real Keycloak tokens of the test-runner
    client (phase 11). rfq() and row_counts() read the API's database directly
    (inherited from EngineDriver)."""

    def __init__(self, base_url: str | None = None, dbname: str = TEST_DB):
        super().__init__()
        self.base_url = base_url
        self.dbname = dbname
        self.client = None
        self.app = None
        self._tokens: dict[str, dict[str, str]] = {}

    def _connect(self):
        from common.config import load_env
        from common.db import connect

        env = load_env()
        return connect(
            user="api_user", password=env["API_PASSWORD"], dbname=self.dbname, autocommit=True
        )

    @contextmanager
    def session(self) -> Iterator[HttpDriver]:
        if self.base_url:
            yield from self._container_session()
        else:
            yield from self._inprocess_session()

    def _container_session(self):
        import httpx

        from common.keycloak import ca_file

        with (
            self._connect() as conn,
            httpx.Client(base_url=self.base_url, timeout=60, verify=ca_file()) as c,
        ):
            self.conn, self.client = conn, c
            try:
                yield self
            finally:
                self.conn = self.client = None

    def _inprocess_session(self):
        from fastapi.testclient import TestClient

        from quote_api.config import load_settings
        from quote_api.main import create_app
        from tests.api.tokens import verifier

        with self._connect() as conn:
            self.conn = conn

            @contextmanager
            def shared():
                yield conn

            unlimited = {
                "guest": "100000/hour",
                "customer": "100000/hour",
                "postcode": "100000/minute",
            }
            settings = load_settings(postgres_db=self.dbname, api={"rate_limits": unlimited})
            self.app = create_app(settings, db_source=shared, tokens=verifier())
            try:
                with conn.transaction(force_rollback=True), TestClient(self.app) as client:
                    self.client = client
                    # accounts linked to real Keycloak users are linked again to the test
                    # tokens by e-mail (inside this rolled-back transaction)
                    conn.execute("UPDATE app.web_user SET subject = NULL WHERE subject IS NOT NULL")
                    yield self
            finally:
                self.conn = self.client = self.app = None

    def _login(self, user_id: str) -> dict[str, str]:
        if user_id not in self._tokens or self.app is None:
            if self.app is not None:
                from tests.api.tokens import bearer

                self._tokens[user_id] = bearer(user_id)
            else:  # real token (5 minutes): fetched again for every call of the stack
                from common.config import load_env
                from common.dev_users import by_id
                from common.keycloak import password_token

                token = password_token(
                    by_id(user_id).username, load_env()["KEYCLOAK_TEST_PASSWORD"], self.base_url
                )
                return {"Authorization": f"Bearer {token}"}
        return self._tokens[user_id]

    def _headers(self, auth: AuthContext) -> dict[str, str]:
        if auth.kind == "GUEST":
            return {}
        return self._login(f"dev-customer-{auth.customer_id}")

    def _check_clock(self, clock: date) -> None:
        if self.app is not None:
            from quote_api.clock import Clock

            self.app.state.clock = Clock(fixed=clock)
            return
        today = self.client.get("/api/v1/admin/status", headers=self._login("dev-admin"))
        if today.status_code != 200 or today.json()["today"] != clock.isoformat():
            raise RuntimeError(
                f"the API's date is not {clock} (set API_FIXED_TODAY={clock} for the container)"
            )

    def submit(self, body: dict, auth: AuthContext, clock: date) -> Reply:
        self._check_clock(clock)
        r = self.client.post("/api/v1/quotes", json=body, headers=self._headers(auth))
        customer = r.json()
        status = 200 if r.status_code == 201 else r.status_code
        analyst = None
        request_id = body.get("request_id") if isinstance(body, dict) else None
        if status == 200 and request_id:
            a = self.client.get(
                f"/api/v1/analyst/requests/{request_id}", headers=self._login("dev-analyst")
            )
            if a.status_code == 200:
                analyst = a.json()
        return Reply(status, customer, analyst)

    def open_guest_link(self, token: str) -> bool:
        return self.client.get(f"/api/v1/guest/requests/{token}").status_code == 200


# --- comparing --------------------------------------------------------------------------------


def actual_rows(case_id: str, reply: Reply) -> list[dict]:
    """The analyst view in the columns of quote_expected.csv."""
    v = reply.analyst
    if v is None:
        return []
    warnings = "|".join(sorted(w["code"] for w in v["warnings"]))
    if not v["options"]:
        codes = sorted({r["code"] for r in v["unpriced_reasons"]})
        return [
            {
                "case_id": case_id,
                "option": "-",
                "request_status": v["request_status"],
                "status": "",
                "price_source": "",
                "service_type": "",
                "vehicle": "",
                "zone": "",
                "road_km": "",
                "chargeable_kg": "",
                "history_scope": "",
                "history_verdict": "",
                "lines": "",
                "net": "",
                "vat": "",
                "gross": "",
                "margin_pct": "",
                "decision_reasons": "|".join(codes),
                "warnings": warnings,
                "review_item": "RFQ:" + "|".join(codes),
            }
        ]
    chargeable = re.search(r"chargeable (\d+) kg", " ".join(v["trace_summary"]))
    out = []
    for o in v["options"]:
        h = o["history"]
        margin = (
            ""
            if o["margin_pct"] is None
            else str(Decimal(o["margin_pct"]).quantize(Decimal("0.1"), "ROUND_HALF_UP"))
        )
        out.append(
            {
                "case_id": case_id,
                "option": o["service_level"],
                "request_status": v["request_status"],
                "status": o["status"],
                "price_source": o["price_source"],
                "service_type": o["service_type"],
                "vehicle": o["vehicle"] if o["service_type"] == "FTL" else "",
                "zone": str(o["zone"]),
                "road_km": str(o["road_km"]),
                "chargeable_kg": chargeable.group(1) if chargeable else "",
                "history_scope": h["scope"] or "",
                "history_verdict": h["verdict"],
                "lines": "|".join(f"{x['charge_code']}={x['amount']}" for x in o["lines"]),
                "net": o["net_eur"],
                "vat": o["vat_eur"],
                "gross": o["gross_eur"],
                "margin_pct": margin,
                "decision_reasons": "|".join(sorted({r["code"] for r in o["decision_reasons"]})),
                "warnings": warnings,
                "review_item": "QUOTE:PENDING_APPROVAL"
                if o["status"] == "PENDING_APPROVAL"
                else "",
            }
        )
    return out


def _same(column: str, expected: str, actual: str) -> bool:
    if column == "lines":

        def parse(text):
            return {k: Decimal(v) for k, v in (p.split("=") for p in text.split("|") if p)}

        return parse(expected) == parse(actual)
    if column in ("net", "vat", "gross", "margin_pct") and expected and actual:
        return Decimal(expected) == Decimal(actual)
    return (expected or "") == (actual or "")


def customer_problems(reply: Reply) -> list[str]:
    """Customer answers never contain cost, margin, history or reason codes."""
    problems = []
    text = json.dumps(reply.customer)

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in FORBIDDEN_KEYS:
                    problems.append(f"customer answer contains '{k}'")
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(reply.customer)
    for code in REASON_CODES:
        if code in text:
            problems.append(f"customer answer contains reason code {code}")
    for o in reply.customer.get("options", []):
        # waiting for approval: no amounts (a replay may show a later state, phase 9)
        if o["status"] == "PENDING_APPROVAL" and (o["gross_eur"] is not None or o["lines"]):
            problems.append(f"{o['service_level']}: amounts shown while waiting for approval")
    return problems


@dataclass
class CaseResult:
    case_id: str
    title: str
    purpose: str
    expected_text: str
    source: str
    actual_text: str = ""
    problems: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems


def summary_text(rows: list[dict]) -> str:
    parts = []
    for r in rows:
        if r["option"] == "-":
            parts.append(f"{r['request_status']} ({r['review_item']})")
            continue
        extra = f", {r['decision_reasons']}" if r["decision_reasons"] else ""
        parts.append(f"{r['option']} {r['status']} gross {r['gross'] or '-'}{extra}")
    return "; ".join(parts)


def read_expected() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    if EXPECTED.exists():
        with EXPECTED.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                out.setdefault(r["case_id"], []).append(r)
    return out


def run_case(
    driver: Driver, case: dict, expected: list[dict], clock: date
) -> tuple[CaseResult, list[dict]]:
    body = read_json(HERE / "requests" / f"{case['id']}.json")
    reply = driver.submit(
        body, auth_of(case["auth"]), date.fromisoformat(str(case.get("clock", clock)))
    )
    result = CaseResult(
        case["id"], case["title"], case["purpose"], case["expected"], case["source"]
    )
    if reply.http_status != 200:
        result.problems.append(f"HTTP {reply.http_status}: {reply.customer}")
        return result, []
    rows = actual_rows(case["id"], reply)
    result.actual_text = summary_text(rows)
    result.problems += customer_problems(reply)
    if case["auth"]["kind"] == "GUEST":
        if not all(o["guest_link"] for o in reply.customer["options"]):
            result.problems.append("guest answer without private link")
    if not expected:
        result.problems.append("no expected row (run build_expected or --write-baseline)")
        return result, rows
    exp = {r["option"]: r for r in expected}
    act = {r["option"]: r for r in rows}
    if set(exp) != set(act):
        result.problems.append(f"options: expected {sorted(exp)}, got {sorted(act)}")
    for option in sorted(set(exp) & set(act)):
        for column in COMPARED:
            if not _same(column, exp[option][column], act[option][column]):
                result.problems.append(
                    f"{option} {column}: expected {exp[option][column]!r}, "
                    f"got {act[option][column]!r}"
                )
    return result, rows


def run_invalid(driver: Driver, item: dict, clock: date) -> CaseResult:
    body = read_json(HERE / "invalid" / item["file"])
    result = CaseResult(
        item["id"], item["file"], "input error", f"{item['field']}: {item['code']}", "CONTRACT"
    )
    reply = driver.submit(body, auth_of(item["auth"]), clock)
    found = [(e["field"], e["code"]) for e in reply.customer.get("errors", [])]
    result.actual_text = f"HTTP {reply.http_status}: " + ", ".join(f"{f}: {c}" for f, c in found)
    if reply.http_status != 422:
        result.problems.append(f"expected HTTP 422, got {reply.http_status}")
    if (item["field"], item["code"]) not in found:
        result.problems.append(f"missing error {item['field']}: {item['code']}")
    for e in reply.customer.get("errors", []):
        if not (e["message_de"] and e["message_en"]):
            result.problems.append(f"{e['code']} without German or English text")
    stored = driver.rfq(body.get("request_id", ""))
    if (
        stored is None
        or stored["status"] != "REJECTED_INPUT"
        or item["code"] not in stored["input_errors"]
    ):
        result.problems.append(f"rejected request not stored as REJECTED_INPUT: {stored}")
    return result


def run_flow(driver: Driver, name: str, clock: date) -> CaseResult:
    flow = yaml.safe_load((HERE / "flows" / name).read_text(encoding="utf-8"))
    result = CaseResult(name.removesuffix(".yaml"), flow["title"], "flow", "", "FLOW")
    auth = auth_of(flow["auth"])
    replies: list[Reply] = []
    texts = []
    for i, step in enumerate(flow["steps"], start=1):
        expect = step["expect"]
        if "submit" in step:
            before = driver.row_counts()
            body = read_json(HERE / step["submit"])
            reply = driver.submit(body, auth, clock)
            replies.append(reply)
            texts.append(f"{i}: HTTP {reply.http_status}")
            p = result.problems
            if reply.http_status != expect["http_status"]:
                p.append(f"step {i}: HTTP {reply.http_status}")
                continue
            options = reply.customer.get("options", [])
            numbers = [(o["quote_number"], o["version"]) for o in options]
            if "options" in expect and len(options) != expect["options"]:
                p.append(f"step {i}: {len(options)} options")
            if "version" in expect and any(v != expect["version"] for _, v in numbers):
                p.append(f"step {i}: versions {numbers}")
            if "same_quotes_as_step" in expect:
                first = replies[expect["same_quotes_as_step"] - 1].customer["options"]
                if numbers != [(o["quote_number"], o["version"]) for o in first]:
                    p.append(f"step {i}: other quotes {numbers}")
            if expect.get("no_new_rows") and driver.row_counts() != before:
                p.append(f"step {i}: rows written: {before} -> {driver.row_counts()}")
            if "same_quote_numbers_as_step" in expect:
                first = replies[expect["same_quote_numbers_as_step"] - 1].customer["options"]
                if [n for n, _ in numbers] != [o["quote_number"] for o in first]:
                    p.append(f"step {i}: quote numbers changed")
                old = [
                    driver.conn.execute(
                        "SELECT status FROM quote.quote WHERE quote_id = %s AND version = %s",
                        (o["quote_number"], o["version"]),
                    ).fetchone()[0]
                    for o in first
                ]
                if any(s != expect["previous_status"] for s in old):
                    p.append(f"step {i}: previous versions {old}")
            if expect.get("guest_link") and not all(o["guest_link"] for o in options):
                p.append(f"step {i}: no guest link")
            if "rfq_status" in expect:
                stored = driver.rfq(body["request_id"])
                if (
                    stored is None
                    or stored["status"] != expect["rfq_status"]
                    or stored["input_errors"] != expect["input_errors"]
                ):
                    p.append(f"step {i}: stored request {stored}")
            texts[-1] += f", quotes {numbers}" if numbers else ""
        elif "open_guest_link" in step:
            spec = step["open_guest_link"]
            if "from_step" in spec:
                link = replies[spec["from_step"] - 1].customer["options"][0]["guest_link"]
                token = link.rsplit("/", 1)[1]
            else:
                token = "x" * 43
            found = driver.open_guest_link(token)
            texts.append(f"{i}: link {'found' if found else 'not found'}")
            if found != expect["found"]:
                result.problems.append(f"step {i}: guest link found={found}")
    result.actual_text = "; ".join(texts)
    return result


# --- running everything -----------------------------------------------------------------------


@dataclass
class RunResult:
    cases: list[CaseResult]
    invalid: list[CaseResult]
    flows: list[CaseResult]
    actual: dict[str, list[dict]]

    @property
    def failed(self) -> list[CaseResult]:
        return [r for r in self.cases + self.invalid + self.flows if not r.passed]


def run_all(driver: Driver | None = None, only: set[str] | None = None) -> RunResult:
    driver = driver or EngineDriver()
    spec = load_cases()
    clock = date.fromisoformat(str(spec["clock"]))
    expected = read_expected()
    cases, invalid, flows, actual = [], [], [], {}
    for case in spec["cases"]:
        if only and case["id"] not in only:
            continue
        with driver.session():
            result, rows = run_case(driver, case, expected.get(case["id"], []), clock)
        cases.append(result)
        actual[case["id"]] = rows
    if not only:
        for item in spec["invalid"]:
            with driver.session():
                invalid.append(run_invalid(driver, item, clock))
        for name in spec["flows"]:
            with driver.session():
                flows.append(run_flow(driver, name, clock))
    return RunResult(cases, invalid, flows, actual)


def write_baseline(run: RunResult) -> int:
    """Rows of BASELINE cases from the engine (review: docs/acceptance/baseline_review.md)."""
    from tests.acceptance.build_expected import COLUMNS, write_expected
    from tests.acceptance.build_expected import read_expected as rows_now

    baseline_ids = {c["id"] for c in load_cases()["cases"] if c["source"] == "BASELINE"}
    kept = [r for r in rows_now() if r["case_id"] not in baseline_ids]
    new = []
    for case_id in sorted(baseline_ids):
        for r in run.actual.get(case_id, []):
            new.append(
                {
                    **{c: "" for c in COLUMNS},
                    **r,
                    "source": "BASELINE",
                    "source_note": "engine output, reviewed (docs/acceptance/baseline_review.md)",
                }
            )
    write_expected(kept + new)
    return len(new)


HEADERS = {
    "engine": [
        "# Phase 8 acceptance test report",
        "",
        "Written by `python -m tests.acceptance.runner --report` (EngineDriver: contract check,",
        "mapping, engine, store, answer; every case rolled back). Clock 2026-11-02.",
    ],
    "http-inprocess": [
        "# Phase 9 acceptance test report (HTTP)",
        "",
        "Written by `python -m tests.acceptance.runner --driver http-inprocess --report`",
        "(HttpDriver: FastAPI TestClient on freight_test, every case rolled back).",
        "Clock 2026-11-02.",
    ],
    "http": [
        "# Phase 9 acceptance test report (HTTP)",
        "",
        "Written by `python -m tests.acceptance.runner --driver http --base-url ... --report`",
        "(HttpDriver against the running API container on freight_test, API_FIXED_TODAY",
        "2026-11-02; requests are committed in freight_test). Same cases and expected answers",
        "as phase 8.",
    ],
}


def report(run: RunResult, driver: str = "engine") -> str:
    def esc(text: str) -> str:
        return str(text).replace("|", "/").replace("\n", " ")

    total = len(run.cases) + len(run.invalid) + len(run.flows)
    lines = [
        *HEADERS[driver],
        "",
        f"Result: **{total - len(run.failed)} of {total} passed** "
        f"({len(run.cases)} cases, {len(run.invalid)} invalid requests, {len(run.flows)} flows).",
        "",
        "## Cases",
        "",
        "| Case | Purpose | Expected | Actual | Pass | Source of expected |",
        "|---|---|---|---|---|---|",
    ]
    for r in run.cases:
        lines.append(
            f"| {r.case_id} | {esc(r.purpose)} | {esc(r.expected_text)} | "
            f"{esc(r.actual_text)} | {'yes' if r.passed else '**no**'} | {r.source} |"
        )
    lines += [
        "",
        "## Invalid requests",
        "",
        "| Id | File | Expected error | Actual | Pass |",
        "|---|---|---|---|---|",
    ]
    for r in run.invalid:
        lines.append(
            f"| {r.case_id} | {r.title} | {esc(r.expected_text)} | {esc(r.actual_text)} | "
            f"{'yes' if r.passed else '**no**'} |"
        )
    lines += ["", "## Flows", "", "| Flow | Title | Steps | Pass |", "|---|---|---|---|"]
    for r in run.flows:
        lines.append(
            f"| {r.case_id} | {esc(r.title)} | {esc(r.actual_text)} | "
            f"{'yes' if r.passed else '**no**'} |"
        )
    if run.failed:
        lines += ["", "## Problems", ""]
        for r in run.failed:
            lines += [f"- {r.case_id}: {esc(p)}" for p in r.problems]
    return "\n".join(lines) + "\n"


def _option(args: list[str], name: str, default: str | None = None) -> str | None:
    return args[args.index(name) + 1] if name in args else default


def make_driver(kind: str, base_url: str | None = None, dbname: str = TEST_DB) -> Driver:
    if kind == "engine":
        return EngineDriver()
    if kind == "http-inprocess":
        return HttpDriver(None, dbname)
    if kind == "http":
        return HttpDriver(base_url or "https://localhost:8443", dbname)
    raise SystemExit(f"unknown driver {kind}: engine, http-inprocess or http")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    kind = _option(args, "--driver", "engine")
    driver = make_driver(kind, _option(args, "--base-url"), _option(args, "--dbname", TEST_DB))
    run = run_all(driver)
    if "--write-baseline" in args:
        print(f"BASELINE rows written: {write_baseline(run)}")
        run = run_all(driver)
    if "--report" in args:
        target = REPORT if kind == "engine" else HTTP_REPORT
        if kind == "http-inprocess":
            target = target.with_name("phase-09-acceptance-http-inprocess.md")
        target.write_bytes(report(run, kind).encode("utf-8"))
        print(f"written {target.relative_to(ROOT)}")
    total = len(run.cases) + len(run.invalid) + len(run.flows)
    print(f"{total - len(run.failed)} of {total} passed")
    for r in run.failed:
        for p in r.problems[:5]:
            print(f"  {r.case_id}: {p}")
    return 0 if not run.failed else 1


if __name__ == "__main__":
    sys.exit(main())
