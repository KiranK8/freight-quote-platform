"""Builds the whole synthetic company in memory and renders every file to bytes.

Order: customers -> contracts -> price lists -> rates, surcharges, diesel, toll, costs ->
price book -> shipment history -> invoices -> ground truth. Nothing is written here;
data_generator.cli writes the files.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from data_generator.common import D, NameGuard, Output, load_forbidden_patterns
from data_generator.contracts import build_contracts, render_contracts
from data_generator.costs import build_costs, render_costs
from data_generator.customers import build_customers, render_customers
from data_generator.diesel import build_diesel, render_diesel
from data_generator.ground_truth import render_ground_truth
from data_generator.invoices import InvoiceLine, build_invoices, render_invoices
from data_generator.model import Contract, Customer, PriceBook, Tariff
from data_generator.rates import build_rates, render_rates
from data_generator.reference import Reference, load_reference
from data_generator.shipments import HistoryBuilder, Shipment, log_odd_prices, render_shipments
from data_generator.surcharges import build_surcharges, render_surcharges
from data_generator.tariffs import build_tariffs, render_tariffs
from data_generator.toll import build_toll, render_toll

SOURCES = [
    "customers",
    "contracts",
    "tariffs",
    "rates",
    "surcharges",
    "diesel",
    "toll",
    "costs",
    "shipments",
    "invoices",
]


@dataclass
class World:
    cfg: dict[str, Any]
    ref: Reference
    guard: NameGuard
    customers: list[Customer]
    contracts: list[Contract]
    tariffs: list[Tariff]
    book: PriceBook
    toll_rows: list[dict[str, Any]]
    shipments: list[Shipment]
    invoices: list[InvoiceLine]
    raw: dict[str, Output] = field(default_factory=dict)  # source -> files and planted issues
    ground_truth: Output = field(default_factory=Output)

    @property
    def planted(self) -> list:
        return [p for source in SOURCES for p in self.raw[source].planted]


def build_world(cfg: dict[str, Any], ref: Reference | None = None) -> World:
    ref = ref or load_reference(cfg["reference_date"])
    guard = NameGuard(load_forbidden_patterns(), ref.organisation_names)
    company = ref.company

    customers = build_customers(cfg, ref, guard)
    contracts = build_contracts(cfg, customers)
    tariffs = build_tariffs(cfg, contracts)
    ftl, part = build_rates(cfg)
    surcharges = build_surcharges(cfg)
    diesel_index, floater_bands = build_diesel(cfg)
    toll_rows = build_toll(cfg)
    subs, cost_lines, ftl_costs, cost_extras = build_costs(cfg, tariffs, ftl)

    book = PriceBook(
        rules=ref.rules,
        service_rules=ref.service_rules,
        customers={c.customer_no: c for c in customers},
        contracts=contracts,
        tariffs=tariffs,
        ftl_rates=ftl,
        part_load_rates=part,
        surcharges=surcharges,
        diesel_index=diesel_index,
        floater_bands=floater_bands,
        subcontractors=subs,
        cost_lines=cost_lines,
        ftl_costs=ftl_costs,
        cost_extras=cost_extras,
        catchment=ref.catchment,
        part_load_cost_factor=D(cfg["costs"]["part_load_cost_factor"]),
    )
    shipments = HistoryBuilder(cfg, ref, book, customers).build()
    invoices = build_invoices(cfg, shipments)

    world = World(
        cfg, ref, guard, customers, contracts, tariffs, book, toll_rows, shipments, invoices
    )
    names = {c.customer_no: c.name for c in customers}
    world.raw["customers"] = render_customers(cfg, customers)
    world.raw["contracts"] = render_contracts(cfg, contracts, customers, company)
    world.raw["tariffs"] = render_tariffs(cfg, tariffs, ref.zone_map_rows, company, names)
    world.raw["rates"] = render_rates(cfg, ftl, part, company)
    world.raw["surcharges"] = render_surcharges(cfg, surcharges, company)
    world.raw["diesel"] = render_diesel(diesel_index, floater_bands)
    world.raw["toll"] = render_toll(toll_rows, company)
    world.raw["costs"] = render_costs(cfg, subs, cost_lines, ftl_costs, cost_extras, company)
    world.raw["shipments"] = render_shipments(cfg, ref, shipments)
    log_odd_prices(world.raw["shipments"], shipments)
    world.raw["invoices"] = render_invoices(invoices)

    world.ground_truth = render_ground_truth(world)
    return world
