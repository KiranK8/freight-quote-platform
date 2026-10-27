"""Records of the synthetic company: customers, contracts, price lists, rates, costs.

Validity periods follow the project convention [valid_from, valid_to): the start day is
included, the end day is not (a file saying "gültig bis 31.12.2026" has valid_to
2027-01-01). Size brackets are (kg_from, kg_to]: over kg_from, up to and including kg_to.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


def valid_on(valid_from: date, valid_to: date | None, day: date) -> bool:
    return valid_from <= day and (valid_to is None or day < valid_to)


@dataclass(frozen=True)
class Customer:
    customer_no: str
    short_name: str  # name without legal form
    legal_form: str
    street: str
    plz: str
    city: str
    contact_first: str
    contact_last: str
    email: str
    phone: str
    payment_terms_days: int
    group: str
    credit_limit: Decimal
    status: str
    aliases: tuple[str, ...]
    legacy_name: str  # spelling in the old system
    in_erp: bool
    in_legacy: bool

    @property
    def name(self) -> str:
        return f"{self.short_name} {self.legal_form}"

    @property
    def contact(self) -> str:
        return f"{self.contact_first} {self.contact_last}"


@dataclass(frozen=True)
class Contract:
    contract_id: str
    customer_no: str
    valid_from: date
    valid_to: date  # first day no longer valid
    price_basis: str  # STANDARD, CUSTOMER or GROUP
    tariff_ref: str  # STD, KT-<customer_no> or GRP-<group>
    discount_pct: Decimal
    diesel_mode: str  # FLOATER or FIXED
    diesel_fixed_pct: Decimal | None
    toll_mode: str  # PERCENT, INCLUDED or PER_KM
    toll_value: Decimal | None  # percent or EUR per km
    payment_terms_days: int
    file: str
    file_format: str  # docx or pdf
    variant: str = "NORMAL"  # NORMAL, CUSTOMER_NO_TYPO, YEAR_ONLY, DISCOUNT_TABLE


@dataclass(frozen=True)
class TariffLine:
    zone: int
    kg_from: int
    kg_to: int
    unit: str  # PER_SHIPMENT or PER_100KG
    price: Decimal | None  # None = on request ("auf Anfrage")


@dataclass(frozen=True)
class Tariff:
    tariff_id: str
    owner: str  # STANDARD, CUSTOMER or GROUP
    owner_ref: str  # customer number or group code ("" for standard)
    tariff_ref: str  # STD, KT-<no>, GRP-<group> (what contracts refer to)
    name: str
    valid_from: date
    valid_to: date
    minimum_charge: Decimal
    lines: tuple[TariffLine, ...]
    file: str

    def line(self, zone: int, kg: int) -> TariffLine:
        for line in self.lines:
            if line.zone == zone and line.kg_from < kg <= line.kg_to:
                return line
        raise LookupError(f"{self.tariff_id}: no price for zone {zone}, {kg} kg")


@dataclass(frozen=True)
class FtlRate:
    valid_from: date
    valid_to: date
    vehicle: str
    km_from: int
    km_to: int | None
    price_per_km: Decimal
    min_price: Decimal


@dataclass(frozen=True)
class PartLoadRate:
    valid_from: date
    valid_to: date
    km_from: int
    km_to: int | None
    price_per_ldm: Decimal


@dataclass(frozen=True)
class SurchargeRule:
    valid_from: date
    valid_to: date
    code: str  # charge code (ref.charge_type)
    name_de: str
    value: Decimal
    unit_text: str
    calc_method: str
    basis_text: str
    conditions: str
    minimum: Decimal | None = None
    free_minutes: int | None = None


@dataclass(frozen=True)
class FloaterBand:
    price_from: Decimal  # included
    price_to: Decimal  # excluded
    pct: Decimal


@dataclass(frozen=True)
class Subcontractor:
    sub_id: str
    name: str
    factor: Decimal
    areas: tuple[str, ...]  # first digit of the postcode areas served


@dataclass(frozen=True)
class CostLine:
    sub_id: str
    valid_from: date
    valid_to: date
    zone: int
    kg_from: int
    kg_to: int
    unit: str
    cost: Decimal


@dataclass(frozen=True)
class FtlCost:
    valid_from: date
    valid_to: date
    vehicle: str
    km_from: int
    km_to: int | None
    cost_per_km: Decimal


@dataclass(frozen=True)
class CostExtra:
    valid_from: date
    valid_to: date
    code: str
    value: Decimal
    unit_text: str


@dataclass
class PriceBook:
    """Everything the reference pricer needs, valid over time."""

    rules: dict[str, Decimal]
    service_rules: list[tuple[str, Decimal, Decimal, int]]
    customers: dict[str, Customer]
    contracts: list[Contract]
    tariffs: list[Tariff]
    ftl_rates: list[FtlRate]
    part_load_rates: list[PartLoadRate]
    surcharges: list[SurchargeRule]
    diesel_index: dict[date, Decimal]  # first day of month -> EUR per litre
    floater_bands: list[FloaterBand]
    subcontractors: list[Subcontractor]
    cost_lines: list[CostLine]
    ftl_costs: list[FtlCost]
    cost_extras: list[CostExtra]
    catchment: list[str]
    part_load_cost_factor: Decimal
    extra: dict = field(default_factory=dict)
