"""Step 16: SHOWN or PENDING_APPROVAL, with every reason.

docs/pricing_rules.md, step 16. SHOWN only if the margin reaches the floor of the service
type, the gross amount is within the auto-quote limit, the history check says WITHIN or
NO_HISTORY, the price comes from a price list, automatic quotes are on and no earlier step
raised a review reason.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from pricing_engine.models import Decision, EngineMessage, HistoryResult
from pricing_engine.reference import ReferenceSnapshot
from pricing_engine.rounding import round_to


def decide(
    snap: ReferenceSnapshot,
    *,
    service_type: str,
    margin_pct: Decimal | None,
    gross: Decimal,
    history: HistoryResult,
    price_source: str,
    review_reasons: Sequence[EngineMessage],
) -> Decision:
    reasons = list(review_reasons)
    policy = snap.margin_policy(service_type)
    if margin_pct is not None and margin_pct < policy.min_margin_pct:
        reasons.append(
            EngineMessage(
                code="MARGIN_BELOW_FLOOR",
                message=f"margin {round_to(margin_pct, 1)} % is below the {service_type} "
                f"minimum of {policy.min_margin_pct} %",
                step=16,
            )
        )
    if gross > policy.max_auto_quote_eur:
        reasons.append(
            EngineMessage(
                code="GROSS_ABOVE_AUTO_LIMIT",
                message=f"gross {gross} EUR is above the auto-quote limit of "
                f"{policy.max_auto_quote_eur} EUR",
                step=16,
            )
        )
    if history.verdict in ("BELOW", "ABOVE"):
        bound = history.p10 if history.verdict == "BELOW" else history.p90
        word = "below p10" if history.verdict == "BELOW" else "above p90"
        reasons.append(
            EngineMessage(
                code=f"HISTORY_{history.verdict}",
                message=f"{round_to(history.value, 2)} per unit is {word} ({bound}) of "  # type: ignore[arg-type]
                f"{history.n} past shipments ({history.scope})",
                step=15,
            )
        )
    if price_source != "TARIFF" and not any(r.code == "HISTORY_FALLBACK" for r in reasons):
        reasons.append(
            EngineMessage(code="HISTORY_FALLBACK", message="price not from a price list", step=7)
        )
    if snap.setting("auto_quote_enabled").lower() != "true":
        reasons.append(
            EngineMessage(code="AUTO_QUOTE_DISABLED", message="automatic quotes are off", step=16)
        )
    seen: set[tuple[str, str]] = set()
    unique = []
    for r in reasons:
        if (r.code, r.message) not in seen:
            seen.add((r.code, r.message))
            unique.append(r)
    return Decision(status="PENDING_APPROVAL" if unique else "SHOWN", reasons=tuple(unique))
