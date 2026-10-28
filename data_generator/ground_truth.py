"""Ground truth: the correct, clean answer for every source file.

Plain CSV (UTF-8, comma, ISO dates, dot decimals, LF line ends). Validity uses the project
convention [valid_from, valid_to). Phase 6 compares its silver/ref tables with these files,
phase 7 the pricing engine with example_expected.csv and lane_history_expected.csv.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any

from data_generator.common import D, Output, csv_bytes, money
from data_generator.pricing_reference import PriceResult, Request, price, standard_factor
from data_generator.reference import MemoryGeoRepository
from pricing_engine.geo import zone_for

if TYPE_CHECKING:
    from data_generator.shipments import Shipment
    from data_generator.world import World

GT = "ground_truth/"


def gt_csv(header: list[str], rows: list[list[Any]]) -> bytes:
    def text(v: Any) -> Any:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, date):
            return v.isoformat()
        return v

    return csv_bytes(header, [[text(v) for v in r] for r in rows], sep=",", newline="\n")


def percentile_cont(values: list[Decimal], p: Decimal) -> Decimal:
    """Linear interpolation between the closest ranks (PostgreSQL percentile_cont)."""
    ordered = sorted(values)
    pos = (len(ordered) - 1) * p
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def round2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def history_window(world: World) -> tuple[date, date]:
    ref_date = world.cfg["reference_date"]
    months = world.ref.history["lookback_months"]
    first = ref_date.replace(day=1)
    y, m = first.year, first.month - months + 1
    while m < 1:
        y, m = y - 1, m + 12
    end = date(ref_date.year + (ref_date.month == 12), ref_date.month % 12 + 1, 1)
    return date(y, m, 1), end


def band_of(world: World, service_type: str, chargeable_kg: int, ldm: Decimal) -> str | None:
    """History weight band: chargeable kg for groupage, loading metres otherwise."""
    value = D(chargeable_kg) if service_type == "GROUPAGE" else ldm
    for code, _measure, low, high in world.ref.history_bands[service_type]:
        if value > low and (high is None or value <= high):
            return code
    return None


def history_measure(s: Shipment) -> tuple[str, Decimal]:
    """Net base freight per 100 kg chargeable (GROUPAGE, PART_LOAD) or per road km (FTL)."""
    if s.service_type == "FTL":
        return "NET_BASE_PER_KM", money(s.result.net_freight / s.road_km)
    return "NET_BASE_PER_100KG", s.result.net_per_100kg


def history_list_measure(world: World, s: Shipment) -> Decimal | None:
    """The standard-list equivalent of the measure (decision 90): net base / (1 - discount
    share) = base freight, x standard list price / price of the list used for the
    shipment's zone and bracket on its date; used by the price check against all customers.
    None when either list has no price (left out of the list percentiles)."""
    kg = s.result.chargeable_kg
    factor = standard_factor(world.book, s.result.tariff_id, s.ship_date, s.zone, kg)
    if factor is None:
        return None
    if s.service_type == "FTL":
        return money(s.result.base_freight * factor / s.road_km)
    return money(s.result.base_freight * factor * 100 / kg)


def lane_history(world: World) -> list[list[Any]]:
    """Expected price history, same rule as the data pipeline (phase 6, decision 63):
    shipments of the window without any data issue (planted issue or odd price),
    without per-shipment prices (groupage up to 100 kg), grouped per scope (CUSTOMER,
    ALL), lane and history band; in groups with at least outlier_min_lane_n shipments,
    values more than outlier_mad_factor x MAD AND more than outlier_min_deviation_pct
    percent from the group median are excluded (decision 71); percentiles of the rest,
    published with at least min_shipments. The percentiles of standard-list equivalents
    (decision 90) use the same shipments."""
    start, end = history_window(world)
    hist = world.ref.history
    mad_factor = Decimal(str(world.cfg["history"].get("outlier_mad_factor", 3)))
    min_pct = Decimal(str(world.cfg["history"].get("outlier_min_deviation_pct", 15)))
    min_n = int(world.cfg["history"].get("outlier_min_lane_n", 10))
    groups: dict[tuple, list[tuple[Decimal, Decimal]]] = {}
    measures: dict[tuple, str] = {}
    for s in world.shipments:
        if s.odd_price or s.planted or not start <= s.ship_date < end:
            continue
        if s.service_type == "GROUPAGE" and s.result.chargeable_kg <= 100:
            continue
        band = band_of(world, s.service_type, s.result.chargeable_kg, s.ldm)
        if band is None:
            continue
        measure, value = history_measure(s)
        list_value = history_list_measure(world, s)
        key = (s.from_plz[:2], s.to_plz[:2], s.service_type, band)
        for scope_key in (("CUSTOMER", s.customer_no, *key), ("ALL", "", *key)):
            groups.setdefault(scope_key, []).append((value, list_value))
            measures[scope_key] = measure
    rows = []
    low, high = hist["low"] / 100, hist["high"] / 100
    for key in sorted(groups):
        pairs = groups[key]
        values = [v for v, _ in pairs]
        median = percentile_cont(values, Decimal("0.5"))
        mad = percentile_cont([abs(v - median) for v in values], Decimal("0.5"))
        if len(values) >= min_n and mad > 0:
            pairs = [
                (v, lv)
                for v, lv in pairs
                if not (
                    abs(v - median) > mad_factor * mad and abs(v - median) > min_pct / 100 * median
                )
            ]
        values = [v for v, _ in pairs]
        list_values = [lv for _, lv in pairs if lv is not None]
        if len(values) < hist["min_shipments"]:
            continue
        list_band = (
            [round2(percentile_cont(list_values, p)) for p in (low, Decimal("0.5"), high)]
            if list_values
            else ["", "", ""]
        )
        rows.append(
            [
                *key,
                len(values),
                round2(percentile_cont(values, low)),
                round2(percentile_cont(values, Decimal("0.5"))),
                round2(percentile_cont(values, high)),
                start,
                end,
                measures[key],
                *list_band,
            ]
        )
    return rows


def example_request(world: World) -> tuple[Request, Any]:
    ex = world.cfg["example"]
    r = ex["request"]
    geo = MemoryGeoRepository(world.ref)
    zres = zone_for(geo, r["from_plz"], r["to_plz"], on_date=r["pickup_date"])
    p = world.ref.packaging[r["packaging"]]
    n = r["pallets"]
    volume = D(r["length_cm"]) * D(r["width_cm"]) * D(r["height_cm"]) / 1000000 * n
    ldm = p.length_cm * p.width_cm / 10000 / world.book.rules["LDM_DIVISOR"] * n
    req = Request(
        ship_date=r["pickup_date"],
        customer_no=ex["customer_no"],
        from_plz=r["from_plz"],
        to_plz=r["to_plz"],
        zone=zres.zone,
        road_km=zres.km,
        actual_kg=D(r["actual_kg"]),
        volume_m3=volume,
        ldm=ldm,
        avis=r["avis"],
        tail_lift_delivery=r["tail_lift_delivery"],
        pallets_exchanged=n if r["pallet_exchange"] else 0,
        goods_value=D(r["goods_value_eur"]),
    )
    return req, zres


def example_rows(world: World, lanes: list[list[Any]]) -> list[list[Any]]:
    ex = world.cfg["example"]
    req, zres = example_request(world)
    res: PriceResult = price(world.book, req)
    vat = money(res.net_total * D(world.cfg["invoices"]["vat_pct"]) / 100)
    lane = [
        r
        for r in lanes
        if r[0] == "CUSTOMER"
        and r[1] == ex["customer_no"]
        and r[2] == req.from_plz[:2]
        and r[3] == req.to_plz[:2]
        and r[4] == res.service_type
        and r[5] == band_of(world, res.service_type, res.chargeable_kg, req.ldm)
    ][0]
    p10, median, p90 = lane[7], lane[8], lane[9]
    per100 = res.net_per_100kg
    verdict = "WITHIN" if p10 <= per100 <= p90 else ("BELOW" if per100 < p10 else "ABOVE")
    items = [
        ("pickup_date", req.ship_date),
        ("customer_no", ex["customer_no"]),
        ("from_plz", req.from_plz),
        ("to_plz", req.to_plz),
        ("road_km", zres.km),
        ("zone", zres.zone),
        ("zone_method", zres.method),
        ("volume_m3", req.volume_m3),
        ("ldm", req.ldm),
        ("chargeable_kg", res.chargeable_kg),
        ("service_type", res.service_type),
        ("contract_id", res.contract_id),
        ("tariff_id", res.tariff_id),
        ("base_freight", res.base_freight),
        ("discount", -res.discount),
        ("net_base_freight", res.net_freight),
        ("diesel_pct", res.diesel_pct),
        ("diesel", res.diesel),
        ("toll", res.toll),
    ]
    items += [(f"extra_{code.lower()}", amount) for code, amount in res.extras.items()]
    items += [
        ("insurance", res.insurance),
        ("net_total", res.net_total),
        ("vat", vat),
        ("gross_total", res.net_total + vat),
        ("subcontractor", res.sub_id),
        ("cost_freight", res.cost_freight),
        ("cost_diesel", res.cost_diesel),
        ("cost_toll", res.cost_toll),
    ]
    items += [(f"cost_{code.lower()}", amount) for code, amount in res.cost_extras.items()]
    items += [
        ("cost_total", res.cost_total),
        ("margin_pct", res.margin_pct),
        ("net_base_per_100kg", per100),
        ("history_band", lane[5]),
        ("history_n", lane[6]),
        ("history_p10", p10),
        ("history_median", median),
        ("history_p90", p90),
        ("history_verdict", verdict),
    ]
    return [[k, v] for k, v in items]


def render_ground_truth(world: World) -> Output:
    out = Output()
    cust = world.customers

    out.add(
        GT + "customers.csv",
        gt_csv(
            [
                "customer_no",
                "name",
                "legal_form",
                "street",
                "plz",
                "city",
                "contact_person",
                "email",
                "phone",
                "payment_terms_days",
                "customer_group",
                "credit_limit_eur",
                "status",
                "in_erp_file",
                "in_legacy_file",
            ],
            [
                [
                    c.customer_no,
                    c.name,
                    c.legal_form,
                    c.street,
                    c.plz,
                    c.city,
                    c.contact,
                    c.email,
                    c.phone,
                    c.payment_terms_days,
                    c.group,
                    f"{c.credit_limit:.2f}",
                    c.status,
                    c.in_erp,
                    c.in_legacy,
                ]
                for c in cust
            ],
        ),
    )
    out.add(
        GT + "customer_aliases.csv",
        gt_csv(
            ["alias", "customer_no"],
            sorted([[a, c.customer_no] for c in cust for a in (c.name, *c.aliases)]),
        ),
    )
    out.add(
        GT + "contracts.csv",
        gt_csv(
            [
                "contract_id",
                "customer_no",
                "valid_from",
                "valid_to",
                "price_basis",
                "tariff_ref",
                "discount_pct",
                "diesel_mode",
                "diesel_fixed_pct",
                "toll_mode",
                "toll_value",
                "payment_terms_days",
                "file",
                "file_format",
            ],
            [
                [
                    c.contract_id,
                    c.customer_no,
                    c.valid_from,
                    c.valid_to,
                    c.price_basis,
                    c.tariff_ref,
                    c.discount_pct,
                    c.diesel_mode,
                    c.diesel_fixed_pct,
                    c.toll_mode,
                    c.toll_value,
                    c.payment_terms_days,
                    "data/raw/synthetic/" + c.file,
                    c.file_format,
                ]
                for c in world.contracts
            ],
        ),
    )
    out.add(
        GT + "tariffs.csv",
        gt_csv(
            [
                "tariff_id",
                "owner",
                "owner_ref",
                "tariff_ref",
                "name",
                "valid_from",
                "valid_to",
                "minimum_charge",
                "file",
            ],
            [
                [
                    t.tariff_id,
                    t.owner,
                    t.owner_ref,
                    t.tariff_ref,
                    t.name,
                    t.valid_from,
                    t.valid_to,
                    t.minimum_charge,
                    "data/raw/synthetic/" + t.file,
                ]
                for t in world.tariffs
            ],
        ),
    )
    out.add(
        GT + "tariff_lines.csv",
        gt_csv(
            [
                "tariff_id",
                "valid_from",
                "valid_to",
                "zone",
                "kg_from",
                "kg_to",
                "unit",
                "price",
                "on_request",
            ],
            [
                [
                    t.tariff_id,
                    t.valid_from,
                    t.valid_to,
                    ln.zone,
                    ln.kg_from,
                    ln.kg_to,
                    ln.unit,
                    "" if ln.price is None else ln.price,
                    ln.price is None,
                ]
                for t in world.tariffs
                for ln in sorted(t.lines, key=lambda x: (x.zone, x.kg_from))
            ],
        ),
    )
    b = world.book
    out.add(
        GT + "ftl_rates.csv",
        gt_csv(
            ["valid_from", "valid_to", "vehicle", "km_from", "km_to", "price_per_km", "min_price"],
            [
                [
                    r.valid_from,
                    r.valid_to,
                    r.vehicle,
                    r.km_from,
                    r.km_to,
                    r.price_per_km,
                    r.min_price,
                ]
                for r in b.ftl_rates
            ],
        ),
    )
    out.add(
        GT + "part_load_rates.csv",
        gt_csv(
            ["valid_from", "valid_to", "km_from", "km_to", "price_per_ldm"],
            [
                [r.valid_from, r.valid_to, r.km_from, r.km_to, r.price_per_ldm]
                for r in b.part_load_rates
            ],
        ),
    )
    out.add(
        GT + "surcharge_rules.csv",
        gt_csv(
            [
                "charge_code",
                "valid_from",
                "valid_to",
                "name_de",
                "value",
                "unit",
                "calc_method",
                "minimum",
                "free_minutes",
            ],
            [
                [
                    s.code,
                    s.valid_from,
                    s.valid_to,
                    s.name_de,
                    s.value,
                    s.unit_text,
                    s.calc_method,
                    s.minimum,
                    s.free_minutes,
                ]
                for s in b.surcharges
            ],
        ),
    )
    out.add(
        GT + "diesel_index.csv",
        gt_csv(
            ["month", "price_eur_per_l"],
            [[m.strftime("%Y-%m"), v] for m, v in sorted(b.diesel_index.items())],
        ),
    )
    out.add(
        GT + "floater_bands.csv",
        gt_csv(
            ["price_from_incl", "price_to_excl", "surcharge_pct"],
            [[x.price_from, x.price_to, x.pct] for x in b.floater_bands],
        ),
    )
    out.add(
        GT + "toll_rates.csv",
        gt_csv(
            [
                "valid_from",
                "valid_to",
                "weight_class",
                "axles",
                "emission_class",
                "co2_class",
                "ct_per_km",
            ],
            [
                [
                    r["valid_from"],
                    r["valid_to"],
                    r["weight_class"],
                    r["axles"],
                    r["emission_class"],
                    r["co2_class"],
                    r["ct_per_km"],
                ]
                for r in world.toll_rows
            ],
        ),
    )
    out.add(
        GT + "subcontractors.csv",
        gt_csv(
            ["sub_id", "name", "cost_factor", "areas"],
            [[s.sub_id, s.name, s.factor, "|".join(s.areas)] for s in b.subcontractors],
        ),
    )
    out.add(
        GT + "cost_rates.csv",
        gt_csv(
            ["sub_id", "valid_from", "valid_to", "zone", "kg_from", "kg_to", "unit", "cost"],
            [
                [c.sub_id, c.valid_from, c.valid_to, c.zone, c.kg_from, c.kg_to, c.unit, c.cost]
                for c in b.cost_lines
            ],
        ),
    )
    out.add(
        GT + "ftl_costs.csv",
        gt_csv(
            ["valid_from", "valid_to", "vehicle", "km_from", "km_to", "cost_per_km"],
            [
                [c.valid_from, c.valid_to, c.vehicle, c.km_from, c.km_to, c.cost_per_km]
                for c in b.ftl_costs
            ],
        ),
    )
    out.add(
        GT + "cost_extras.csv",
        gt_csv(
            ["code", "valid_from", "valid_to", "value", "unit"],
            [[e.code, e.valid_from, e.valid_to, e.value, e.unit_text] for e in b.cost_extras],
        ),
    )

    out.add(
        GT + "shipments_clean.csv",
        gt_csv(
            [
                "shipment_no",
                "ship_date",
                "customer_no",
                "from_plz",
                "to_plz",
                "zone",
                "road_km",
                "service_type",
                "service_level",
                "packaging",
                "pallets",
                "stackable",
                "actual_kg",
                "volume_m3",
                "ldm",
                "chargeable_kg",
                "contract_id",
                "tariff_id",
                "list_base_freight",
                "base_freight",
                "discount",
                "net_freight",
                "net_per_100kg",
                "diesel_pct",
                "diesel",
                "toll",
                "extras",
                "extras_total",
                "insurance",
                "goods_value",
                "net_total",
                "sub_id",
                "cost_total",
                "odd_price",
                "is_example_lane",
                "source_file",
            ],
            [_shipment_row(s) for s in world.shipments],
        ),
    )
    out.add(
        GT + "invoices_clean.csv",
        gt_csv(
            [
                "invoice_no",
                "invoice_date",
                "customer_no",
                "shipment_no",
                "correct_net",
                "invoiced_net",
                "vat",
                "gross",
                "deviation",
            ],
            [
                [
                    i.invoice_no,
                    i.invoice_date,
                    i.customer_no,
                    i.shipment_no,
                    i.correct_net,
                    i.net,
                    i.vat,
                    i.gross,
                    i.deviation,
                ]
                for i in world.invoices
            ],
        ),
    )
    lanes = lane_history(world)
    out.add(
        GT + "lane_history_expected.csv",
        gt_csv(
            [
                "scope",
                "customer_no",
                "from_plz2",
                "to_plz2",
                "service_type",
                "band_code",
                "n",
                "p10",
                "median",
                "p90",
                "window_from",
                "window_to",
                "measure",
                "list_p10",
                "list_median",
                "list_p90",
            ],
            lanes,
        ),
    )
    out.add(GT + "example_expected.csv", gt_csv(["item", "value"], example_rows(world, lanes)))
    planted = [p for source in world.raw.values() for p in source.planted]
    out.add(
        GT + "planted_issues.csv",
        gt_csv(
            [
                "file",
                "location",
                "issue_type",
                "original_value",
                "correct_value",
                "expected_handling",
            ],
            [
                [
                    "data/raw/synthetic/" + p.file,
                    p.location,
                    p.issue_type,
                    p.original_value,
                    p.correct_value,
                    p.expected_handling,
                ]
                for p in sorted(planted, key=lambda p: (p.file, _line(p.location), p.issue_type))
            ],
        ),
    )
    return out


def _line(location: str) -> int:
    if location.startswith("line "):
        return int(location[5:].split(",")[0])
    return 0


def _shipment_row(s: Shipment) -> list[Any]:
    r = s.result
    req = s.request
    return [
        s.shipment_no,
        s.ship_date,
        s.customer_no,
        s.from_plz,
        s.to_plz,
        s.zone,
        s.road_km,
        r.service_type,
        s.service_level,
        s.packaging,
        s.pallets,
        s.stackable,
        s.actual_kg,
        s.volume_m3,
        s.ldm,
        r.chargeable_kg,
        r.contract_id or "",
        r.tariff_id,
        s.list_base,
        r.base_freight,
        r.discount,
        r.net_freight,
        r.net_per_100kg,
        r.diesel_pct,
        r.diesel,
        r.toll,
        "|".join(f"{k}={v}" for k, v in r.extras.items()),
        r.extras_total,
        r.insurance,
        req.goods_value or "",
        r.net_total,
        r.sub_id,
        r.cost_total,
        s.odd_price,
        s.is_example_lane,
        "data/raw/synthetic/" + s.file,
    ]
