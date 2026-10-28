"""Step 2: the reference snapshot - every reference row valid on one price date.

load_snapshot() reads the ref tables once (as api_user) into an immutable
ReferenceSnapshot; with_geography() adds the postcodes, distance and zone of a request
(phase 4 geo module). The pricing steps only read the snapshot: no database access, no
clock, so the same request and snapshot always give the same result, and a saved quote
can be recalculated from the snapshot rows stored in its trace (to_json / from_json).

Every row keeps the id of its source (tariff line id, surcharge id, contract id, cell
reference) for the calculation trace. snapshot_builder() makes small fake snapshots for
unit tests.
"""

from __future__ import annotations

import dataclasses
import types
import typing
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row

from pricing_engine import geo


class MissingReference(LookupError):
    """A rule or rate needed for the calculation is not valid on the price date."""

    def __init__(self, what: str, detail: str):
        self.what = what
        super().__init__(f"{what}: {detail}")


# --- rows ------------------------------------------------------------------------------


@dataclass(frozen=True)
class RuleValue:
    code: str
    value: Decimal
    status: str
    valid_from: date


@dataclass(frozen=True)
class ServiceTypeRule:
    service_type: str
    max_chargeable_kg: Decimal
    max_ldm: Decimal
    priority: int


@dataclass(frozen=True)
class MarginPolicy:
    service_type: str
    min_margin_pct: Decimal
    max_auto_quote_eur: Decimal
    approval_role: str
    valid_from: date


@dataclass(frozen=True)
class HistoryBand:
    service_type: str
    band_code: str
    measure: str  # KG or LDM
    from_value: Decimal
    to_value: Decimal | None


@dataclass(frozen=True)
class ChargeType:
    charge_code: str
    name_de: str
    name_en: str
    category: str
    vat_applicable: bool
    sort_order: int


@dataclass(frozen=True)
class ServiceLevel:
    code: str
    name_en: str
    transit_days: int
    charge_code: str | None


@dataclass(frozen=True)
class Packaging:
    code: str
    name_en: str
    max_height_cm: Decimal | None
    counts_as_pallet: bool
    # phase 8: defaults for missing dimensions (request contract); empty = no fixed size
    length_cm: Decimal | None = None
    width_cm: Decimal | None = None
    default_stackable: bool = False


@dataclass(frozen=True)
class Customer:
    customer_no: str
    name: str
    customer_group: str | None
    status: str


@dataclass(frozen=True)
class Contract:
    contract_id: str
    customer_no: str
    valid_from: date
    valid_to: date | None
    tariff_ref: str
    discount_pct: Decimal
    diesel_mode: str  # FLOATER or FIXED
    diesel_fixed_pct: Decimal | None
    toll_mode: str  # PERCENT, INCLUDED or PER_KM
    toll_value: Decimal | None
    dq_status: str


@dataclass(frozen=True)
class Tariff:
    tariff_id: str
    tariff_ref: str
    owner: str  # CUSTOMER, GROUP, STANDARD
    owner_ref: str
    valid_from: date
    valid_to: date | None
    minimum_charge: Decimal | None


@dataclass(frozen=True)
class TariffLine:
    tariff_line_id: str
    tariff_id: str
    zone: int
    kg_from: int
    kg_to: int
    unit: str  # PER_100KG or PER_SHIPMENT
    price: Decimal | None
    on_request: bool
    cell_ref: str | None


@dataclass(frozen=True)
class PartLoadRate:
    km_from: int
    km_to: int | None
    price_per_ldm: Decimal
    valid_from: date
    cell_ref: str | None


@dataclass(frozen=True)
class FtlRate:
    vehicle: str
    km_from: int
    km_to: int | None
    price_per_km: Decimal
    min_price: Decimal
    valid_from: date
    cell_ref: str | None


@dataclass(frozen=True)
class SurchargeRule:
    surcharge_id: str
    charge_code: str
    calc_method: str
    value: Decimal
    min_amount: Decimal | None
    max_amount: Decimal | None


@dataclass(frozen=True)
class DieselIndex:
    month: date
    price: Decimal


@dataclass(frozen=True)
class FloaterBand:
    price_from: Decimal
    price_to: Decimal
    surcharge_pct: Decimal


@dataclass(frozen=True)
class TollRate:
    weight_class: str
    axles: str
    emission_class: str
    co2_class: int
    ct_per_km: Decimal
    valid_from: date


@dataclass(frozen=True)
class VehicleTollClass:
    vehicle: str
    toll_weight_class: str
    toll_axles: str
    toll_emission_class: str


@dataclass(frozen=True)
class Subcontractor:
    sub_id: str
    areas: tuple[str, ...]


@dataclass(frozen=True)
class CostRate:
    service_type: str
    sub_id: str | None
    zone: int | None
    kg_from: int | None
    kg_to: int | None
    vehicle: str | None
    km_from: int | None
    km_to: int | None
    unit: str  # PER_100KG, PER_SHIPMENT, PER_KM
    cost: Decimal
    valid_from: date
    cell_ref: str | None


@dataclass(frozen=True)
class CostExtra:
    charge_code: str
    calc_method: str
    value: Decimal
    valid_from: date


@dataclass(frozen=True)
class LaneHistory:
    scope: str  # CUSTOMER or ALL
    customer_no: str | None
    from_plz2: str
    to_plz2: str
    service_type: str
    band_code: str
    measure: str
    n: int
    p10: Decimal
    median: Decimal
    p90: Decimal
    list_p10: Decimal
    list_median: Decimal
    list_p90: Decimal
    history_rule_id: str
    history_as_of: date


@dataclass(frozen=True)
class ZoneBand:
    zone: int
    km_from: int
    km_to: int | None


@dataclass(frozen=True)
class Location:
    plz: str
    city: str
    state: str | None
    plz2: str
    accuracy: str  # EXACT, PLZ3_CENTROID, PLZ2_CENTROID
    is_island: bool
    island_surcharge: bool
    review_required: bool
    review_reason: str | None


@dataclass(frozen=True)
class Geography:
    """Postcodes, distance and zone of one pickup/delivery pair (phase 4 geo module)."""

    from_plz: str
    to_plz: str
    start: Location | None
    end: Location | None
    road_km: int | None
    straight_km: Decimal | None
    zone: int | None
    zone_method: str | None
    decisive_plz2: str | None
    problem_code: str | None = None  # POSTCODE_INVALID / POSTCODE_UNKNOWN
    problem: str | None = None


# --- the snapshot ----------------------------------------------------------------------


@dataclass(frozen=True)
class ReferenceSnapshot:
    price_date: date
    today: date  # the day the snapshot was taken (pickup date check, quote issue date)
    rules: tuple[RuleValue, ...] = ()
    service_type_rules: tuple[ServiceTypeRule, ...] = ()
    margin_policies: tuple[MarginPolicy, ...] = ()
    vat_rate: Decimal | None = None
    settings: tuple[tuple[str, str], ...] = ()
    history_bands: tuple[HistoryBand, ...] = ()
    min_shipments: int = 5
    zone_bands: tuple[ZoneBand, ...] = ()
    charge_types: tuple[ChargeType, ...] = ()
    service_levels: tuple[ServiceLevel, ...] = ()
    packaging: tuple[Packaging, ...] = ()
    customers: tuple[Customer, ...] = ()
    contracts: tuple[Contract, ...] = ()
    tariffs: tuple[Tariff, ...] = ()
    tariff_lines: tuple[TariffLine, ...] = ()
    part_load_rates: tuple[PartLoadRate, ...] = ()
    ftl_rates: tuple[FtlRate, ...] = ()
    surcharges: tuple[SurchargeRule, ...] = ()
    diesel_index: tuple[DieselIndex, ...] = ()
    floater_bands: tuple[FloaterBand, ...] = ()
    toll_rates: tuple[TollRate, ...] = ()
    vehicle_toll_classes: tuple[VehicleTollClass, ...] = ()
    subcontractors: tuple[Subcontractor, ...] = ()
    cost_rates: tuple[CostRate, ...] = ()
    cost_extras: tuple[CostExtra, ...] = ()
    lane_history: tuple[LaneHistory, ...] = ()
    geography: tuple[Geography, ...] = ()

    # Lookups (all read-only). Missing values raise MissingReference.

    def rule(self, code: str) -> Decimal:
        for r in self.rules:
            if r.code == code:
                return r.value
        raise MissingReference(code, f"no value valid on {self.price_date}")

    def rule_row(self, code: str) -> RuleValue:
        for r in self.rules:
            if r.code == code:
                return r
        raise MissingReference(code, f"no value valid on {self.price_date}")

    def setting(self, key: str) -> str:
        for k, v in self.settings:
            if k == key:
                return v
        raise MissingReference(f"quote_settings.{key}", "not set")

    def margin_policy(self, service_type: str) -> MarginPolicy:
        for m in self.margin_policies:
            if m.service_type == service_type:
                return m
        raise MissingReference(f"margin_policy.{service_type}", f"none on {self.price_date}")

    def charge_type(self, code: str) -> ChargeType:
        for c in self.charge_types:
            if c.charge_code == code:
                return c
        raise MissingReference(f"charge_type.{code}", "unknown charge code")

    def service_level(self, code: str) -> ServiceLevel | None:
        return next((s for s in self.service_levels if s.code == code), None)

    def packaging_type(self, code: str) -> Packaging | None:
        return next((p for p in self.packaging if p.code == code), None)

    def customer(self, customer_no: str) -> Customer | None:
        return next((c for c in self.customers if c.customer_no == customer_no), None)

    def surcharge(self, charge_code: str) -> SurchargeRule:
        rows = [s for s in self.surcharges if s.charge_code == charge_code]
        if len(rows) != 1:
            raise MissingReference(
                f"surcharge_rule.{charge_code}", f"{len(rows)} rules valid on {self.price_date}"
            )
        return rows[0]

    def cost_extra(self, charge_code: str) -> CostExtra:
        rows = [c for c in self.cost_extras if c.charge_code == charge_code]
        if len(rows) != 1:
            raise MissingReference(
                f"cost_extra.{charge_code}", f"{len(rows)} rows valid on {self.price_date}"
            )
        return rows[0]

    def geography_for(self, from_plz: str, to_plz: str) -> Geography | None:
        return next(
            (g for g in self.geography if g.from_plz == from_plz and g.to_plz == to_plz), None
        )

    def with_geography(self, *items: Geography) -> ReferenceSnapshot:
        known = {(g.from_plz, g.to_plz) for g in items}
        kept = tuple(g for g in self.geography if (g.from_plz, g.to_plz) not in known)
        return replace(self, geography=kept + tuple(items))


# --- JSON (for the trace and recompute) -------------------------------------------------


def _encode(value: Any) -> Any:
    if dataclasses.is_dataclass(value):
        return {
            f.name: _encode(getattr(value, f.name))
            for f in dataclasses.fields(value)
            if not f.name.startswith("_")
        }
    if isinstance(value, tuple | list):
        return [_encode(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _decode(tp: Any, value: Any) -> Any:
    origin = typing.get_origin(tp)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        return None if value is None else _decode(args[0], value)
    if origin is tuple:
        args = typing.get_args(tp)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_decode(args[0], v) for v in value)
        return tuple(_decode(a, v) for a, v in zip(args, value, strict=True))
    if dataclasses.is_dataclass(tp):
        hints = typing.get_type_hints(tp)
        return tp(
            **{
                f.name: _decode(hints[f.name], value[f.name])
                for f in dataclasses.fields(tp)
                if not f.name.startswith("_") and f.name in value
            }
        )
    if tp is Decimal:
        return Decimal(value)
    if tp is date:
        return date.fromisoformat(value)
    return value


def to_json(snapshot: ReferenceSnapshot) -> dict[str, Any]:
    return _encode(snapshot)


def from_json(data: dict[str, Any]) -> ReferenceSnapshot:
    return _decode(ReferenceSnapshot, data)


def subset_for(
    snapshot: ReferenceSnapshot,
    *,
    customer_no: str | None,
    from_plz: str,
    to_plz: str,
    zone: int | None,
) -> ReferenceSnapshot:
    """The rows one request can use: stored in the trace, enough to recompute the quote.

    Large tables are cut to the request's customer, zone, lane and postcode pair; small
    tables are kept whole.
    """
    customer = snapshot.customer(customer_no) if customer_no else None
    group = customer.customer_group if customer else None
    owners = {("STANDARD", "")} | ({("CUSTOMER", customer_no)} if customer_no else set())
    if group:
        owners.add(("GROUP", group))
    tariffs = tuple(t for t in snapshot.tariffs if (t.owner, t.owner_ref) in owners)
    tariff_ids = {t.tariff_id for t in tariffs}
    plz2 = (from_plz[:2], to_plz[:2])
    return replace(
        snapshot,
        customers=tuple(c for c in snapshot.customers if c.customer_no == customer_no),
        contracts=tuple(c for c in snapshot.contracts if c.customer_no == customer_no),
        tariffs=tariffs,
        tariff_lines=tuple(
            line
            for line in snapshot.tariff_lines
            if line.tariff_id in tariff_ids and (zone is None or line.zone == zone)
        ),
        cost_rates=tuple(
            c for c in snapshot.cost_rates if c.service_type != "GROUPAGE" or c.zone == zone
        ),
        lane_history=tuple(
            h
            for h in snapshot.lane_history
            if (h.from_plz2, h.to_plz2) == plz2 and h.customer_no in (None, customer_no)
        ),
        geography=tuple(
            g for g in snapshot.geography if (g.from_plz, g.to_plz) == (from_plz, to_plz)
        ),
    )


# --- loading from the database ------------------------------------------------------------

_VALID = "valid_from <= %(d)s AND (valid_to IS NULL OR %(d)s < valid_to)"


def _rows(conn: psycopg.Connection, query: str, params: dict | None = None) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query, params or {}).fetchall()


def _make(cls: type, rows: Iterable[dict]) -> tuple:
    names = [f.name for f in dataclasses.fields(cls) if not f.name.startswith("_")]
    return tuple(cls(**{n: r[n] for n in names}) for r in rows)


def load_snapshot(
    conn: psycopg.Connection, price_date: date, today: date | None = None
) -> ReferenceSnapshot:
    """Read every reference row valid on price_date (connect as api_user)."""
    d = {"d": price_date}
    rules = tuple(
        RuleValue(r["rule_code"], r["value"], r["value_status"], r["valid_from"])
        for r in _rows(conn, f"SELECT * FROM ref.conversion_rule WHERE {_VALID}", d)
    )
    vat = _rows(conn, f"SELECT rate FROM ref.vat_rate WHERE country = 'DE' AND {_VALID}", d)
    hist_rule = _rows(conn, f"SELECT * FROM ref.history_rule WHERE {_VALID}", d)
    bands: list[dict] = []
    if hist_rule:
        bands = _rows(
            conn,
            "SELECT * FROM ref.history_weight_band WHERE rule_id = %(r)s "
            "ORDER BY service_type, from_value",
            {"r": hist_rule[0]["rule_id"]},
        )
    surcharges = tuple(
        SurchargeRule(
            r["surcharge_id"],
            r["charge_code"],
            r["calc_method"],
            r["value"],
            r["min_amount"],
            r["max_amount"],
        )
        for r in _rows(conn, f"SELECT * FROM ref.surcharge_rule WHERE {_VALID}", d)
    )
    return ReferenceSnapshot(
        price_date=price_date,
        today=today or date.today(),
        rules=rules,
        service_type_rules=_make(
            ServiceTypeRule,
            _rows(conn, f"SELECT * FROM ref.service_type_rule WHERE {_VALID} ORDER BY priority", d),
        ),
        margin_policies=_make(
            MarginPolicy, _rows(conn, f"SELECT * FROM ref.margin_policy WHERE {_VALID}", d)
        ),
        vat_rate=vat[0]["rate"] if vat else None,
        settings=tuple(
            (r["key"], r["value"]) for r in _rows(conn, "SELECT key, value FROM ref.quote_settings")
        ),
        history_bands=tuple(
            HistoryBand(
                r["service_type"], r["band_code"], r["measure"], r["from_value"], r["to_value"]
            )
            for r in bands
        ),
        min_shipments=hist_rule[0]["min_shipments"] if hist_rule else 5,
        zone_bands=_make(
            ZoneBand,
            _rows(
                conn,
                f"SELECT * FROM ref.zone_band WHERE tariff_id = 'STANDARD' AND {_VALID} "
                "ORDER BY zone",
                d,
            ),
        ),
        charge_types=_make(ChargeType, _rows(conn, "SELECT * FROM ref.charge_type")),
        service_levels=_make(ServiceLevel, _rows(conn, "SELECT * FROM ref.service_level")),
        packaging=_make(Packaging, _rows(conn, "SELECT * FROM ref.packaging_type")),
        customers=_make(
            Customer, _rows(conn, "SELECT * FROM ref.customer WHERE is_current ORDER BY 1")
        ),
        contracts=_make(
            Contract, _rows(conn, f"SELECT * FROM ref.customer_contract WHERE {_VALID}", d)
        ),
        tariffs=_make(Tariff, _rows(conn, f"SELECT * FROM ref.tariff WHERE {_VALID}", d)),
        tariff_lines=_make(
            TariffLine,
            _rows(
                conn,
                "SELECT l.* FROM ref.tariff_line AS l JOIN ref.tariff AS t USING (tariff_id) "
                "WHERE t.valid_from <= %(d)s AND (t.valid_to IS NULL OR %(d)s < t.valid_to) "
                "ORDER BY l.tariff_id, l.zone, l.kg_from",
                d,
            ),
        ),
        part_load_rates=_make(
            PartLoadRate,
            _rows(conn, f"SELECT * FROM ref.part_load_rate WHERE {_VALID} ORDER BY km_from", d),
        ),
        ftl_rates=_make(
            FtlRate,
            _rows(conn, f"SELECT * FROM ref.ftl_rate WHERE {_VALID} ORDER BY vehicle, km_from", d),
        ),
        surcharges=surcharges,
        diesel_index=tuple(
            DieselIndex(r["month"], r["price_eur_per_l"])
            for r in _rows(
                conn,
                "SELECT month, price_eur_per_l FROM ref.diesel_index WHERE month <= %(d)s "
                "ORDER BY month",
                d,
            )
        ),
        floater_bands=_make(
            FloaterBand, _rows(conn, "SELECT * FROM ref.diesel_floater_band ORDER BY price_from")
        ),
        toll_rates=_make(TollRate, _rows(conn, f"SELECT * FROM ref.toll_rate WHERE {_VALID}", d)),
        vehicle_toll_classes=_make(
            VehicleTollClass, _rows(conn, "SELECT * FROM ref.vehicle_toll_class")
        ),
        subcontractors=_make(Subcontractor, _rows(conn, "SELECT * FROM ref.subcontractor")),
        cost_rates=_make(
            CostRate,
            _rows(
                conn,
                f"SELECT * FROM ref.cost_rate WHERE {_VALID} "
                "ORDER BY service_type, sub_id, zone, kg_from, vehicle, km_from",
                d,
            ),
        ),
        cost_extras=_make(
            CostExtra, _rows(conn, f"SELECT * FROM ref.cost_extra WHERE {_VALID}", d)
        ),
        lane_history=_make(LaneHistory, _rows(conn, "SELECT * FROM ref.lane_price_history")),
    )


def load_geography(
    conn: psycopg.Connection, from_plz: str, to_plz: str, on_date: date
) -> Geography:
    """Postcodes, road km and zone of a pair (phase 4 geo module, may fill the cache)."""
    repo = geo.DbGeoRepository(conn)
    try:
        start, end = geo.lookup_plz(repo, from_plz), geo.lookup_plz(repo, to_plz)
        dist = geo.distance_km(repo, start.plz, end.plz, on_date)
        zone = geo.zone_for(repo, start.plz, end.plz, on_date=on_date)
    except geo.InvalidPostcode as exc:
        return Geography(
            from_plz, to_plz, None, None, None, None, None, None, None, "POSTCODE_INVALID", str(exc)
        )
    except geo.UnknownPostcode as exc:
        return Geography(
            from_plz, to_plz, None, None, None, None, None, None, None, "POSTCODE_UNKNOWN", str(exc)
        )
    return Geography(
        from_plz=from_plz,
        to_plz=to_plz,
        start=_location(start),
        end=_location(end),
        road_km=dist.km,
        straight_km=dist.straight_km,
        zone=zone.zone,
        zone_method=zone.method,
        decisive_plz2=zone.decisive_plz2,
    )


def _location(p: geo.PostalInfo) -> Location:
    return Location(
        plz=p.plz,
        city=p.city,
        state=p.state,
        plz2=p.plz2,
        accuracy=p.accuracy,
        is_island=p.is_island,
        island_surcharge=p.island_surcharge,
        review_required=p.review_required,
        review_reason=p.review_reason,
    )


# --- fake snapshots for unit tests ----------------------------------------------------------


def snapshot_builder(
    price_date: date = date(2026, 11, 10), today: date = date(2026, 10, 27), **overrides: Any
) -> ReferenceSnapshot:
    """A small, complete snapshot with the values of the worked example (unit tests).

    Only the rows the example needs plus a few neighbours (zone 7 brackets 1500-3000 kg,
    the 30/50/100 kg brackets of zone 1). Pass keyword arguments to replace whole tables.
    """
    D = Decimal
    y0, y1 = date(2026, 1, 1), date(2027, 1, 1)
    rules = {
        "CBM_TO_KG": "250",
        "LDM_TO_KG": "1500",
        "LDM_DIVISOR": "2.4",
        "TRUCK_LDM": "13.6",
        "TRUCK_MAX_KG": "24000",
        "GROUPAGE_ROUND_KG": "100",
        "STACKABLE_LDM_FACTOR": "0.5",
        "DETOUR_FACTOR": "1.25",
        "MIN_DISTANCE_KM": "5",
        "BREAK_WEIGHT_ENABLED": "0",
        "VEHICLE_7_5T_MAX_KG": "2500",
        "VEHICLE_7_5T_MAX_LDM": "6",
        "VEHICLE_12T_MAX_KG": "5000",
        "VEHICLE_12T_MAX_LDM": "7.2",
        "TOLL_KM_SHARE": "0.9",
        "TOLL_CO2_CLASS": "1",
        "REVIEW_ZONE_EDGE_KM": "15",
        "PART_LOAD_COST_FACTOR": "1.15",
        "MAX_LENGTH_CM": "1360",
        "MAX_WIDTH_CM": "245",
        "MAX_HEIGHT_CM": "270",
        "MAX_UNIT_WEIGHT_KG": "10000",
        "PICKUP_LEAD_WORKING_DAYS": "1",
        "PICKUP_MAX_DAYS_AHEAD": "90",
    }
    std, std_lines = "STD-20260101", []
    zone7 = [(1500, 2000, "16.40"), (2000, 2500, "15.80"), (2500, 3000, "15.10")]
    for kg_from, kg_to, price in zone7:
        std_lines.append(
            TariffLine(
                f"{std}/7/{kg_from}", std, 7, kg_from, kg_to, "PER_100KG", D(price), False, None
            )
        )
    for kg_from, kg_to, price in [
        (0, 30, "45.00"),
        (30, 50, "48.00"),
        (50, 100, "52.00"),
        (100, 200, "28.09"),
    ]:
        unit = "PER_SHIPMENT" if kg_to <= 100 else "PER_100KG"
        std_lines.append(
            TariffLine(f"{std}/1/{kg_from}", std, 1, kg_from, kg_to, unit, D(price), False, None)
        )
    surcharge_values = [
        ("TOLL", "PERCENT_OF_BASE", "9.5", None),
        ("AVIS", "PER_SHIPMENT", "15", None),
        ("TAIL_LIFT_PICKUP", "PER_SHIPMENT", "25", None),
        ("TAIL_LIFT_DELIVERY", "PER_SHIPMENT", "25", None),
        ("PALLET_EXCHANGE", "PER_UNIT", "4.5", None),
        ("ADR", "PER_100KG", "3", None),
        ("EXPRESS", "PERCENT_OF_BASE", "35", None),
        ("FIXED_DAY", "PER_SHIPMENT", "20", None),
        ("FIXED_TIME", "PER_SHIPMENT", "45", None),
        ("ISLAND", "PER_SHIPMENT", "45", None),
        ("INSURANCE", "PERCENT_OF_GOODS_VALUE", "0.1", "10.00"),
        ("WAITING_TIME", "PER_HOUR", "40", None),
    ]
    snap = ReferenceSnapshot(
        price_date=price_date,
        today=today,
        rules=tuple(RuleValue(k, D(v), "ASSUMPTION", date(2024, 1, 1)) for k, v in rules.items()),
        service_type_rules=(
            ServiceTypeRule("GROUPAGE", D(3000), D(6), 1),
            ServiceTypeRule("PART_LOAD", D(15000), D(11), 2),
            ServiceTypeRule("FTL", D(24000), D("13.6"), 3),
        ),
        margin_policies=tuple(
            MarginPolicy(t, D(m), D(5000), "ANALYST", date(2024, 1, 1))
            for t, m in (("GROUPAGE", 12), ("PART_LOAD", 10), ("FTL", 8))
        ),
        vat_rate=D(19),
        settings=(
            ("validity_days", "14"),
            ("auto_quote_enabled", "true"),
            ("guest_price_mode", "STANDARD_TARIFF_ONLY"),
        ),
        history_bands=tuple(
            HistoryBand("GROUPAGE", f"KG_{t:04d}", "KG", D(f), D(t))
            for f, t in (
                (0, 500),
                (500, 1000),
                (1000, 1500),
                (1500, 2000),
                (2000, 2500),
                (2500, 3000),
            )
        )
        + (
            HistoryBand("PART_LOAD", "LDM_00_08", "LDM", D(0), D(8)),
            HistoryBand("PART_LOAD", "LDM_08_10", "LDM", D(8), D(10)),
            HistoryBand("PART_LOAD", "LDM_10_11", "LDM", D(10), D(11)),
            HistoryBand("FTL", "FTL_ALL", "LDM", D(0), None),
        ),
        zone_bands=tuple(
            ZoneBand(z, f, t)
            for z, f, t in (
                (1, 0, 100),
                (2, 100, 200),
                (3, 200, 300),
                (4, 300, 400),
                (5, 400, 500),
                (6, 500, 650),
                (7, 650, 800),
                (8, 800, None),
            )
        ),
        charge_types=tuple(
            ChargeType(code, name, name, cat, True, order)
            for code, name, cat, order in (
                ("BASE_FREIGHT", "Base freight", "FREIGHT", 10),
                ("MIN_CHARGE", "Minimum charge", "FREIGHT", 20),
                ("DISCOUNT", "Discount", "DISCOUNT", 30),
                ("DIESEL", "Diesel surcharge", "SURCHARGE", 40),
                ("TOLL", "Toll surcharge", "SURCHARGE", 50),
                ("ADR", "Dangerous goods surcharge", "SURCHARGE", 60),
                ("ISLAND", "Island surcharge", "SURCHARGE", 70),
                ("AVIS", "Delivery notification", "ACCESSORIAL", 80),
                ("TAIL_LIFT_PICKUP", "Tail lift at pickup", "ACCESSORIAL", 90),
                ("TAIL_LIFT_DELIVERY", "Tail lift at delivery", "ACCESSORIAL", 100),
                ("PALLET_EXCHANGE", "Pallet exchange", "ACCESSORIAL", 110),
                ("EXPRESS", "Express surcharge", "ACCESSORIAL", 120),
                ("FIXED_DAY", "Fixed delivery day", "ACCESSORIAL", 130),
                ("FIXED_TIME", "Fixed delivery time", "ACCESSORIAL", 140),
                ("WAITING_TIME", "Waiting time", "ACCESSORIAL", 150),
                ("INSURANCE", "Cargo insurance", "INSURANCE", 160),
            )
        ),
        service_levels=(
            ServiceLevel("STANDARD", "Standard", 2, None),
            ServiceLevel("EXPRESS", "Express", 1, "EXPRESS"),
            ServiceLevel("FIXED_DAY", "Fixed delivery day", 2, "FIXED_DAY"),
            ServiceLevel("FIXED_TIME", "Fixed delivery time", 2, "FIXED_TIME"),
        ),
        packaging=(
            Packaging("EUP", "Euro pallet", D(220), True, D(120), D(80), False),
            Packaging("HALF_PAL", "Half pallet", D(220), True, D(80), D(60), False),
            Packaging("CARTON", "Carton", None, False, None, None, True),
            Packaging("OTHER", "Other package", None, False, None, None, False),
        ),
        customers=(
            Customer("4711", "Example customer", "INDUSTRY", "ACTIVE"),
            Customer("5382", "Blocked customer", "INDUSTRY", "BLOCKED"),
        ),
        contracts=(
            Contract(
                "RV-2026-4711",
                "4711",
                y0,
                y1,
                "STD",
                D("8.00"),
                "FLOATER",
                None,
                "PERCENT",
                D("9.5"),
                "OK",
            ),
        ),
        tariffs=(Tariff(std, "STD", "STANDARD", "", y0, y1, D("45.00")),),
        tariff_lines=tuple(std_lines),
        part_load_rates=tuple(
            PartLoadRate(f, t, D(p), y0, None)
            for f, t, p in (
                (0, 100, "35"),
                (100, 250, "55"),
                (250, 500, "80"),
                (500, 750, "105"),
                (750, None, "125"),
            )
        ),
        ftl_rates=tuple(
            FtlRate(v, f, t, D(p), D(m), y0, None)
            for v, m, prices in (
                ("7.5t", "250", ("1.56", "1.23", "1.05", "0.96", "0.90")),
                ("12t", "320", ("1.95", "1.54", "1.31", "1.20", "1.13")),
                ("40t", "450", ("2.60", "2.05", "1.75", "1.60", "1.50")),
            )
            for (f, t), p in zip(
                ((0, 100), (100, 250), (250, 500), (500, 750), (750, None)), prices, strict=True
            )
        ),
        surcharges=tuple(
            SurchargeRule(f"{c}-20260101", c, m, D(v), D(mn) if mn else None, None)
            for c, m, v, mn in surcharge_values
        ),
        diesel_index=(
            DieselIndex(date(2026, 9, 1), D("1.633")),
            DieselIndex(date(2026, 10, 1), D("1.620")),
        ),
        floater_bands=tuple(
            FloaterBand(D(f), D(t), D(p))
            for f, t, p in (
                ("1.550", "1.600", "10.75"),
                ("1.600", "1.650", "11.50"),
                ("1.650", "1.700", "12.25"),
            )
        ),
        toll_rates=(
            TollRate("über 18 t", "5 und mehr", "Euro VI", 1, D("34.80"), y0),
            TollRate("12 t bis 18 t", "alle", "Euro VI", 1, D("25.10"), y0),
            TollRate("7,5 t bis unter 12 t", "alle", "Euro VI", 1, D("17.40"), y0),
        ),
        vehicle_toll_classes=(
            VehicleTollClass("7.5t", "7,5 t bis unter 12 t", "alle", "Euro VI"),
            VehicleTollClass("12t", "12 t bis 18 t", "alle", "Euro VI"),
            VehicleTollClass("40t", "über 18 t", "5 und mehr", "Euro VI"),
        ),
        subcontractors=(
            Subcontractor("SUB1", ("7", "8", "9")),
            Subcontractor("SUB2", ("0", "1")),
            Subcontractor("SUB3", ("2", "3", "4", "5", "6")),
        ),
        cost_rates=tuple(
            CostRate("GROUPAGE", sub, z, f, t, None, None, None, u, D(c), y0, None)
            for sub, z, f, t, u, c in (
                ("SUB1", 7, 1500, 2000, "PER_100KG", "12.35"),
                ("SUB1", 7, 2000, 2500, "PER_100KG", "11.90"),
                ("SUB1", 7, 2500, 3000, "PER_100KG", "11.37"),
                ("SUB3", 1, 0, 30, "PER_SHIPMENT", "31.00"),
                ("SUB3", 1, 30, 50, "PER_SHIPMENT", "33.00"),
                ("SUB3", 1, 50, 100, "PER_SHIPMENT", "36.00"),
                ("SUB3", 1, 100, 200, "PER_100KG", "19.70"),
            )
        )
        + tuple(
            CostRate("FTL", None, None, None, None, v, f, t, "PER_KM", D(c), y0, None)
            for v, costs in (
                ("7.5t", ("1.17", "0.92", "0.79", "0.72", "0.68")),
                ("12t", ("1.46", "1.16", "0.98", "0.90", "0.85")),
                ("40t", ("1.95", "1.54", "1.31", "1.20", "1.13")),
            )
            for (f, t), c in zip(
                ((0, 100), (100, 250), (250, 500), (500, 750), (750, None)), costs, strict=True
            )
        ),
        cost_extras=tuple(
            CostExtra(c, m, D(v), y0)
            for c, m, v in (
                ("AVIS", "PER_SHIPMENT", "5"),
                ("TAIL_LIFT_PICKUP", "PER_SHIPMENT", "18"),
                ("TAIL_LIFT_DELIVERY", "PER_SHIPMENT", "18"),
                ("PALLET_EXCHANGE", "PER_UNIT", "3.5"),
                ("ADR", "PER_100KG", "2.2"),
                ("ISLAND", "PER_SHIPMENT", "32"),
                ("INSURANCE", "PERCENT_OF_GOODS_VALUE", "0.06"),
            )
        ),
        lane_history=tuple(
            LaneHistory(
                scope,
                cust,
                "20",
                "80",
                "GROUPAGE",
                "KG_2500",
                "NET_BASE_PER_100KG",
                14,
                D("13.90"),
                D("14.60"),
                D("15.40"),
                D("14.96"),
                D("15.87"),
                D("16.74"),
                "HIST_2026",
                date(2026, 10, 31),
            )
            for scope, cust in (("CUSTOMER", "4711"), ("ALL", None))
        ),
        geography=(
            Geography(
                "20457",
                "80331",
                Location("20457", "Hamburg", "Hamburg", "20", "EXACT", False, False, False, None),
                Location("80331", "München", "Bayern", "80", "EXACT", False, False, False, None),
                764,
                D("611.250"),
                7,
                "MAP_FROM_DEPOT",
                "80",
            ),
        ),
    )
    return replace(snap, **overrides) if overrides else snap
