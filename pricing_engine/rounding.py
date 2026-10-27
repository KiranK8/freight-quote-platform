"""Rounding helpers: every amount is Decimal, rounded half-up (docs/pricing_rules.md)."""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

HUNDRED = Decimal(100)
ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    """Round an amount half-up to cents (379.2 -> 379.20, 40.1189 -> 40.12)."""
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def round_to(value: Decimal, places: int) -> Decimal:
    """Round half-up to a number of decimals (margin 21.029 -> 21.0 with places=1)."""
    return Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def percent_of(amount: Decimal, pct: Decimal) -> Decimal:
    """pct % of an amount, rounded to cents (348.86 x 11.5 % = 40.12)."""
    return money(amount * pct / HUNDRED)


def ceil_kg(value: Decimal) -> int:
    """Round a weight up to whole kg (1440.2 -> 1441)."""
    return math.ceil(value)


def ceil_to_step(value: int, step: int) -> int:
    """Round up to a multiple of step (2350, 100 -> 2400)."""
    return math.ceil(value / step) * step


def fmt_number(value: Decimal) -> str:
    """A rate without trailing zeros for descriptions (9.5000 -> 9.5, 15.00 -> 15)."""
    text = f"{Decimal(value).normalize():f}"
    return text
