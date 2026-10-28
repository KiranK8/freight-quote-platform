"""Data models of the pricing engine: the request going in, the result coming out.

The request models check what can be checked without reference data (step 1, first
part): positive dimensions and weights, ADR lines need UN numbers, insurance needs a goods
value, a request is either a customer's or a guest's. Checks that need rules or dates
(size limits, working day, known postcodes) are in pricing_engine/validation.py.

parse_request() turns JSON (as the website will send it in phase 9) into a QuoteRequest
or a list of EngineMessage errors with codes, never an exception.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

ServiceType = Literal["GROUPAGE", "PART_LOAD", "FTL"]
Status = Literal["SHOWN", "PENDING_APPROVAL"]
HistoryVerdict = Literal["WITHIN", "ABOVE", "BELOW", "NO_HISTORY"]
PriceSource = Literal["TARIFF", "HISTORY_FALLBACK"]
RequestStatus = Literal["PRICED", "NEEDS_APPROVAL", "REJECTED_INPUT"]
LineBasis = Literal["PER_100KG", "PER_KG", "PER_LDM", "PER_PALLET", "PER_KM", "PERCENT", "FLAT"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- messages --------------------------------------------------------------------------


class EngineMessage(_Model):
    """An error, warning or review reason: a stable code plus a plain-language text."""

    code: str
    message: str
    step: int | None = None
    field: str | None = None


class InvalidRequest(ValueError):
    """Raised inside the request validators; the text starts with the error code."""


def _fail(code: str, message: str) -> None:
    raise InvalidRequest(f"{code}: {message}")


# --- request ---------------------------------------------------------------------------


class Address(_Model):
    plz: str = Field(min_length=1, max_length=10)
    country: str = Field(default="DE", pattern=r"^[A-Z]{2}$")
    city: str | None = None
    company: str | None = None
    street: str | None = None


class Guest(_Model):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")
    company: str | None = None
    phone: str | None = None


class GoodsLine(_Model):
    quantity: int
    packaging_code: str = Field(min_length=1)
    description: str | None = None
    length_cm: Decimal
    width_cm: Decimal
    height_cm: Decimal
    weight_per_unit_kg: Decimal | None = None
    total_weight_kg: Decimal | None = None
    stackable: bool = False
    adr_class: str | None = Field(default=None, pattern=r"^[1-9](\.[1-6])?$")
    un_numbers: tuple[str, ...] = ()

    @field_validator("quantity")
    @classmethod
    def _quantity(cls, v: int) -> int:
        if v < 1:
            _fail("DIMENSION_INVALID", f"quantity must be at least 1, got {v}")
        return v

    @field_validator("length_cm", "width_cm", "height_cm")
    @classmethod
    def _positive_dimension(cls, v: Decimal) -> Decimal:
        if v <= 0:
            _fail("DIMENSION_INVALID", f"dimensions must be greater than 0 cm, got {v}")
        return v

    @field_validator("un_numbers")
    @classmethod
    def _un_numbers(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        for n in v:
            if not (len(n) == 4 and n.isdigit()):
                _fail("ADR_NEEDS_UN_NUMBERS", f"UN numbers have 4 digits, got '{n}'")
        return v

    @model_validator(mode="after")
    def _weight_and_adr(self) -> GoodsLine:
        if self.weight_per_unit_kg is None and self.total_weight_kg is None:
            _fail("WEIGHT_INVALID", "give the weight per unit or the total weight")
        for w in (self.weight_per_unit_kg, self.total_weight_kg):
            if w is not None and w <= 0:
                _fail("WEIGHT_INVALID", f"weights must be greater than 0 kg, got {w}")
        if self.adr_class is not None and not self.un_numbers:
            _fail("ADR_NEEDS_UN_NUMBERS", "dangerous goods (ADR) need at least one UN number")
        return self

    @property
    def is_adr(self) -> bool:
        return self.adr_class is not None or bool(self.un_numbers)

    @property
    def line_weight_kg(self) -> Decimal:
        """Total weight of the line: given, or weight per unit x quantity."""
        if self.total_weight_kg is not None:
            return self.total_weight_kg
        return self.weight_per_unit_kg * self.quantity  # type: ignore[operator]


class Accessorials(_Model):
    avis: bool = False
    tail_lift_pickup: bool = False
    tail_lift_delivery: bool = False
    pallet_exchange: bool = False


class QuoteRequest(_Model):
    """A freight request: who asks, from where to where, when, what, which extras."""

    request_id: str = Field(min_length=1, max_length=100)
    previous_request_id: str | None = None  # a changed request replaces this one (version 2)
    customer_no: str | None = None
    guest: Guest | None = None
    customer_reference: str | None = None
    pickup: Address
    delivery: Address
    pickup_date: date
    service_levels: tuple[str, ...] = ("STANDARD",)
    lines: tuple[GoodsLine, ...] = Field(min_length=1)
    accessorials: Accessorials = Accessorials()
    goods_value_eur: Decimal | None = None
    insurance: bool = False
    dedicated_truck: bool = False
    temperature_controlled: bool = False
    notes: str | None = None
    # phase 8 (request contract): stored with the request, not used for the price
    pickup_window: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    delivery_date: date | None = None

    @model_validator(mode="after")
    def _who_and_insurance(self) -> QuoteRequest:
        if (self.customer_no is None) == (self.guest is None):
            _fail("CONTACT_MISSING", "a request needs either a customer number or a guest e-mail")
        if self.insurance and (self.goods_value_eur is None or self.goods_value_eur <= 0):
            _fail("INSURANCE_NEEDS_GOODS_VALUE", "insurance needs the goods value in EUR")
        if self.goods_value_eur is not None and self.goods_value_eur < 0:
            _fail("INSURANCE_NEEDS_GOODS_VALUE", "the goods value cannot be negative")
        return self

    @property
    def is_guest(self) -> bool:
        return self.customer_no is None

    @property
    def is_adr(self) -> bool:
        return any(line.is_adr for line in self.lines)


def parse_request(data: dict[str, Any]) -> tuple[QuoteRequest | None, list[EngineMessage]]:
    """Build a QuoteRequest from JSON data; errors come back as coded messages."""
    try:
        return QuoteRequest.model_validate(data), []
    except ValidationError as exc:
        errors = []
        for err in exc.errors():
            text = str(err.get("ctx", {}).get("error", err["msg"]))
            code, _, message = text.partition(": ")
            if not (code.isupper() and message):
                code, message = "REQUEST_INVALID", err["msg"]
            where = ".".join(str(p) for p in err["loc"])
            errors.append(EngineMessage(code=code, message=message, step=1, field=where or None))
        return None, errors


# --- result ----------------------------------------------------------------------------


class Measures(_Model):
    """Step 3: what the goods measure and weigh."""

    volume_m3: Decimal
    ldm: Decimal
    actual_kg: Decimal
    volume_kg: Decimal
    ldm_kg: Decimal
    raw_chargeable_kg: int  # highest of the three, whole kg (decides the service type)
    chargeable_kg: int  # after the groupage rounding (charged)
    pallets: int  # units whose packaging counts as a pallet (pallet exchange)
    packages: int


class PriceLine(_Model):
    """One line of the quote (quote.quote_line)."""

    charge_code: str
    description: str
    basis: LineBasis
    rate: Decimal
    quantity: Decimal
    unit: str
    amount: Decimal
    vat_rate: Decimal = Decimal(0)
    source_rule_id: str | None = None
    source_tariff_line_id: str | None = None


class CostLine(_Model):
    code: str
    amount: Decimal
    source: str | None = None


class CostResult(_Model):
    """Step 13: estimated cost of carrying the shipment."""

    sub_id: str | None
    lines: tuple[CostLine, ...]
    total: Decimal | None  # None if a cost row is missing


class HistoryResult(_Model):
    """Step 15: the price compared with past shipments of the lane."""

    verdict: HistoryVerdict
    scope: Literal["CUSTOMER", "ALL"] | None = None
    compared: Literal["NET_BASE", "STANDARD_EQUIVALENT"] | None = None
    band_code: str | None = None
    measure: str | None = None
    value: Decimal | None = None  # unrounded
    n: int = 0
    p10: Decimal | None = None
    median: Decimal | None = None
    p90: Decimal | None = None


class Decision(_Model):
    """Step 16: shown to the customer or waiting for approval, and why."""

    status: Status
    reasons: tuple[EngineMessage, ...] = ()


class QuoteOption(_Model):
    """One priced service level: becomes one quote."""

    service_level: str
    service_type: ServiceType
    vehicle: str | None
    price_source: PriceSource
    customer_no: str | None
    contract_id: str | None
    tariff_id: str | None
    zone: int
    road_km: int
    lines: tuple[PriceLine, ...]
    net_base: Decimal
    discount: Decimal  # positive amount (shown as a negative line)
    net_total: Decimal
    vat: Decimal
    gross_total: Decimal
    cost: CostResult
    margin_pct: Decimal | None  # unrounded
    base_per_100kg: Decimal | None  # net base per 100 kg chargeable, unrounded
    history: HistoryResult
    decision: Decision
    warnings: tuple[EngineMessage, ...] = ()

    @property
    def margin_display(self) -> str:
        from pricing_engine.rounding import round_to

        return "-" if self.margin_pct is None else f"{round_to(self.margin_pct, 1)}"


class QuoteResult(_Model):
    """Everything the engine returns for one request."""

    request_id: str
    status: RequestStatus
    price_date: date
    engine_version: str
    measures: Measures | None = None
    options: tuple[QuoteOption, ...] = ()
    unpriced: tuple[EngineMessage, ...] = ()  # why nothing could be priced (NEEDS_APPROVAL)
    warnings: tuple[EngineMessage, ...] = ()
    errors: tuple[EngineMessage, ...] = ()  # input errors (REJECTED_INPUT)
    trace: dict[str, Any] = Field(default_factory=dict)
