"""Unit tests of the request contract (common/contracts), without a database.

A fake ValidationContext (fixed clock 2026-11-02, rules and packaging of the fake
snapshot, a postcode lookup that knows a few postcodes) checks the structure and business
rules, the mapping with packaging defaults, the answers and the exported JSON Schemas.
"""

from datetime import date
from decimal import Decimal as D

import pytest

from common.contracts import export
from common.contracts.mapping import to_engine_request, to_quote_response
from common.contracts.messages import AuthContext, QuoteResponse
from common.contracts.validation import (
    Located,
    add_working_days,
    context_from_snapshot,
    parse_body,
    validate_body,
)
from pricing_engine import engine
from pricing_engine.reference import snapshot_builder

TODAY = date(2026, 11, 2)  # Monday
KNOWN = {"20457": "Hamburg", "80331": "Bayern", "22113": "Hamburg"}
SNAP = snapshot_builder()
CUSTOMER = AuthContext(kind="CUSTOMER", user_id="u1", customer_id="4711")
GUEST = AuthContext(kind="GUEST", captcha_verified=True)


def locate(plz: str) -> Located:
    if plz in KNOWN:
        return Located(True, state=KNOWN[plz])
    return Located(False, code="POSTCODE_UNKNOWN")


CTX = context_from_snapshot(SNAP, TODAY, locate)


def body(**changes) -> dict:
    data = {
        "request_id": "3f8e2c1a-7b4d-4e59-a6f0-2d1c9b8e7a65",
        "pickup": {"plz": "20457", "date": "2026-11-10"},
        "delivery": {"plz": "80331"},
        "lines": [
            {
                "quantity": 4,
                "packaging": "EUP",
                "height_cm": 150,
                "total_weight_kg": 1450,
                "stackable": False,
            }
        ],
        "extras": {"avis": True, "tail_lift_delivery": True, "pallet_exchange": True},
        "goods_value_eur": 18000,
        "insurance_requested": True,
        "terms_accepted": True,
    }
    data.update(changes)
    return data


def codes(data: dict, auth: AuthContext = CUSTOMER) -> list[tuple[str | None, str]]:
    parsed, errors = parse_body(data)
    if parsed is not None:
        errors = validate_body(parsed, auth, CTX)
    return [(e.field, e.code) for e in errors]


def test_valid_example_has_no_errors():
    assert codes(body()) == []


@pytest.mark.parametrize(
    "change, expected",
    [
        ({"customer_no": "4711"}, ("customer_no", "FIELD_NOT_ALLOWED")),
        ({"schema_version": "2.0"}, ("schema_version", "SCHEMA_VERSION_UNSUPPORTED")),
        ({"service_levels": ["NIGHT"]}, ("service_levels[0]", "SERVICE_LEVEL_UNKNOWN")),
        ({"request_id": "abc"}, ("request_id", "FIELD_INVALID")),
        (
            {"pickup": {"plz": "20457", "date": "2026-11-08"}},
            ("pickup.date", "PICKUP_NOT_WORKING_DAY"),
        ),
        ({"pickup": {"plz": "20457", "date": "2026-11-02"}}, ("pickup.date", "PICKUP_TOO_EARLY")),
        ({"pickup": {"plz": "20457", "date": "2026-10-30"}}, ("pickup.date", "PICKUP_IN_PAST")),
        ({"pickup": {"plz": "20457", "date": "2027-02-02"}}, ("pickup.date", "PICKUP_TOO_FAR")),
        ({"pickup": {"plz": "2045", "date": "2026-11-10"}}, ("pickup.plz", "POSTCODE_INVALID")),
        ({"delivery": {"plz": "00000"}}, ("delivery.plz", "POSTCODE_UNKNOWN")),
        ({"lines": []}, ("lines", "LINES_MISSING")),
        ({"adr": {"un_numbers": []}}, ("adr.un_numbers", "ADR_NEEDS_UN_NUMBERS")),
        ({"goods_value_eur": None}, ("goods_value_eur", "INSURANCE_NEEDS_GOODS_VALUE")),
        ({"terms_accepted": False}, ("terms_accepted", "TERMS_NOT_ACCEPTED")),
        ({"service_levels": ["FIXED_DAY"]}, ("fixed_date", "FIXED_DATE_REQUIRED")),
    ],
)
def test_single_error_codes(change, expected):
    assert expected in codes(body(**change))


def test_line_errors_with_json_paths():
    lines = [
        {"quantity": 1, "packaging": "EUP", "height_cm": 0, "total_weight_kg": 100},
        {"quantity": 1, "packaging": "CARTON", "total_weight_kg": 10},
        {
            "quantity": 1,
            "packaging": "CRATE",
            "length_cm": 50,
            "width_cm": 50,
            "height_cm": 50,
            "total_weight_kg": 10,
        },
        {"quantity": 1, "packaging": "EUP", "height_cm": 250, "total_weight_kg": 25000},
    ]
    found = codes(body(lines=lines))
    assert ("lines[0].height_cm", "DIMENSION_INVALID") in found
    assert ("lines[1].length_cm", "DIMENSIONS_REQUIRED") in found
    assert ("lines[2].packaging", "PACKAGING_UNKNOWN") in found
    assert ("lines[3].height_cm", "DIMENSION_TOO_LARGE") in found  # EUP max 220 cm
    assert ("lines", "WEIGHT_TOO_HIGH") in found


def test_guest_rules():
    assert ("guest.email", "GUEST_EMAIL_REQUIRED") in codes(body(), GUEST)
    assert ("guest.email", "GUEST_EMAIL_INVALID") in codes(body(guest={"email": "x@y"}), GUEST)
    no_captcha = AuthContext(kind="GUEST")
    assert (None, "CAPTCHA_REQUIRED") in codes(body(guest={"email": "a@b.de"}), no_captcha)
    assert ("guest", "GUEST_NOT_ALLOWED") in codes(body(guest={"email": "a@b.de"}))


def test_working_days_skip_weekend_and_holiday():
    assert add_working_days(date(2026, 11, 6), 1, "Hamburg") == date(2026, 11, 9)
    assert add_working_days(date(2026, 12, 24), 1, "Hamburg") == date(2026, 12, 28)


def test_error_texts_in_both_languages():
    parsed, _ = parse_body(body(pickup={"plz": "20457", "date": "2026-11-08"}))
    item = validate_body(parsed, CUSTOMER, CTX)[0]
    assert "Sonntag" in item.message_de and "Sunday" in item.message_en


def test_mapping_fills_packaging_defaults_and_customer_from_login():
    parsed, _ = parse_body(body())
    request, defaults = to_engine_request(parsed, CUSTOMER, CTX)
    assert request.customer_no == "4711" and request.guest is None
    assert (request.lines[0].length_cm, request.lines[0].width_cm) == (D(120), D(80))
    assert [d.field for d in defaults] == ["lines[0].length_cm", "lines[0].width_cm"]
    result = engine.price(request, SNAP.with_geography(*SNAP.geography))
    assert result.options[0].gross_total == D("592.76")


def test_customer_answer_hides_cost_margin_history_and_reasons():
    parsed, _ = parse_body(body())
    request, defaults = to_engine_request(parsed, CUSTOMER, CTX)
    strict = SNAP.__class__(
        **{
            **SNAP.__dict__,
            "settings": (
                ("validity_days", "14"),
                ("auto_quote_enabled", "false"),
                ("guest_price_mode", "STANDARD_TARIFF_ONLY"),
            ),
        }
    )
    result = engine.price(request, strict)
    answer = to_quote_response(result, None, defaults)
    text = answer.model_dump_json()
    for word in ("cost", "margin", "hist", "AUTO_QUOTE_DISABLED", "reason"):
        assert word not in text
    option = answer.options[0]
    assert option.status == "PENDING_APPROVAL" and option.gross_eur is None and not option.lines
    assert [m.code for m in answer.messages] == ["PRICE_IN_REVIEW", "DEFAULTS_APPLIED"]


def test_exported_schemas_are_up_to_date():
    for name, model in export.MODELS.items():
        path = export.OUT / f"{name}.schema.json"
        assert path.read_text(encoding="utf-8") == export.schema_text(model), (
            f"{path.name} is out of date: run python -m common.contracts.export"
        )


def test_response_model_has_no_internal_fields():
    fields = set(QuoteResponse.model_json_schema()["$defs"]["Option"]["properties"])
    assert not fields & {"cost_eur", "margin_pct", "history", "decision_reasons"}
