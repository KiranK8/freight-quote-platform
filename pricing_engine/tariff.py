"""Step 6: customer, contract and price list valid on the price date.

docs/pricing_rules.md, step 6. Price list order: the customer's own list, else the list
of the customer's group, else the standard list; guests get the standard list only
(quote setting guest_price_mode). Two lists on the same level -> MULTIPLE_TARIFFS.
"""

from __future__ import annotations

from dataclasses import dataclass

from pricing_engine.models import EngineMessage
from pricing_engine.reference import Contract, Customer, ReferenceSnapshot, Tariff


@dataclass(frozen=True)
class PriceList:
    customer: Customer | None
    contract: Contract | None
    tariff: Tariff | None  # groupage price list; None when none is valid
    level: str | None  # CUSTOMER, GROUP or STANDARD
    problem: EngineMessage | None = None


def contract_for(snap: ReferenceSnapshot, customer_no: str | None) -> Contract | None:
    """The customer's contract valid on the price date (the snapshot holds only valid ones)."""
    if customer_no is None:
        return None
    found = [c for c in snap.contracts if c.customer_no == customer_no]
    if len(found) > 1:
        raise LookupError(f"{len(found)} contracts of {customer_no} valid on {snap.price_date}")
    return found[0] if found else None


def price_list_for(snap: ReferenceSnapshot, customer: Customer | None) -> PriceList:
    contract = contract_for(snap, customer.customer_no if customer else None)
    levels: list[tuple[str, str]] = []
    # Guests (customer None) get the standard list only (guest_price_mode STANDARD_TARIFF_ONLY,
    # the only mode the rule schema allows).
    if customer is not None:
        levels.append(("CUSTOMER", customer.customer_no))
        if customer.customer_group:
            levels.append(("GROUP", customer.customer_group))
    levels.append(("STANDARD", ""))
    for owner, owner_ref in levels:
        found = [t for t in snap.tariffs if t.owner == owner and t.owner_ref == owner_ref]
        if len(found) > 1:
            ids = ", ".join(sorted(t.tariff_id for t in found))
            return PriceList(
                customer,
                contract,
                None,
                owner,
                EngineMessage(
                    code="MULTIPLE_TARIFFS",
                    message=f"{len(found)} {owner.lower()} price lists valid on "
                    f"{snap.price_date}: {ids}",
                    step=6,
                ),
            )
        if found:
            return PriceList(customer, contract, found[0], owner)
    return PriceList(customer, contract, None, None)
