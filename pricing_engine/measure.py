"""Step 3: measures - volume, loading metres, actual and chargeable weight.

docs/pricing_rules.md, step 3. Rules: CBM_TO_KG, LDM_DIVISOR, LDM_TO_KG,
STACKABLE_LDM_FACTOR (and GROUPAGE_ROUND_KG in service_type.chargeable_kg).
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from pricing_engine.models import GoodsLine, Measures
from pricing_engine.reference import ReferenceSnapshot
from pricing_engine.rounding import ceil_kg

M3 = Decimal("0.001")
LDM = Decimal("0.01")


def line_volume_m3(line: GoodsLine) -> Decimal:
    """L x W x H in m3 x quantity (unrounded)."""
    return line.length_cm * line.width_cm * line.height_cm / Decimal(1_000_000) * line.quantity


def line_ldm(line: GoodsLine, snap: ReferenceSnapshot) -> Decimal:
    """Floor space / truck width x quantity; stackable goods x STACKABLE_LDM_FACTOR."""
    ldm = line.length_cm * line.width_cm / Decimal(10_000) / snap.rule("LDM_DIVISOR")
    ldm *= line.quantity
    if line.stackable:
        ldm *= snap.rule("STACKABLE_LDM_FACTOR")
    return ldm


def measure_goods(lines: Sequence[GoodsLine], snap: ReferenceSnapshot) -> Measures:
    """Step 3 for the goods lines of a request (chargeable kg before the groupage rounding)."""
    volume = sum((line_volume_m3(x) for x in lines), Decimal(0)).quantize(M3, ROUND_HALF_UP)
    ldm = sum((line_ldm(x, snap) for x in lines), Decimal(0)).quantize(LDM, ROUND_HALF_UP)
    actual = sum((x.line_weight_kg for x in lines), Decimal(0))
    pallets = 0
    for x in lines:
        pack = snap.packaging_type(x.packaging_code)
        if pack is not None and pack.counts_as_pallet:
            pallets += x.quantity
    return measures_from_totals(actual, volume, ldm, pallets, sum(x.quantity for x in lines), snap)


def measures_from_totals(
    actual_kg: Decimal,
    volume_m3: Decimal,
    ldm: Decimal,
    pallets: int,
    packages: int,
    snap: ReferenceSnapshot,
) -> Measures:
    """Chargeable weight = highest of actual, volume and loading-metre weight, whole kg up."""
    volume_kg = volume_m3 * snap.rule("CBM_TO_KG")
    ldm_kg = ldm * snap.rule("LDM_TO_KG")
    raw = ceil_kg(max(actual_kg, volume_kg, ldm_kg))
    return Measures(
        volume_m3=volume_m3,
        ldm=ldm,
        actual_kg=actual_kg,
        volume_kg=volume_kg,
        ldm_kg=ldm_kg,
        raw_chargeable_kg=raw,
        chargeable_kg=raw,
        pallets=pallets,
        packages=packages,
    )
