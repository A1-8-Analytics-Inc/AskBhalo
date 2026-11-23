"""Reusable commercial entitlement: history window by access tier.

Internal curated history is retained independently of what a customer may query.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.entitlement.identity import resolve_caller
from data_platform.models.forecast import ProductEntitlement

FREE_HISTORY_YEARS = 1
PAID_HISTORY_YEARS = 5
DEFAULT_TIER = "FREE"


@dataclass(frozen=True)
class EntitlementDecision:
    tier: str
    product_slug: str
    history_years: int
    available_history_start: date | None
    available_history_end: date | None
    entitled_history_start: date
    entitled_history_end: date
    requested_start: date | None
    requested_end: date | None
    permitted: bool
    message: str | None = None


def resolve_access_tier(request: Request | None, explicit: str | None = None) -> str:
    """Return the server-assigned plan. Client-declared tiers are ignored."""
    del explicit  # callers must not self-declare a subscription
    return resolve_caller(request).plan


def history_years_for_tier(tier: str) -> int:
    if tier.upper() == "PAID":
        return PAID_HISTORY_YEARS
    return FREE_HISTORY_YEARS


def entitled_start_date(tier: str, as_of: date | None = None) -> date:
    as_of = as_of or datetime.now(timezone.utc).date()
    years = history_years_for_tier(tier)
    return as_of - timedelta(days=365 * years)


def load_entitlement(session: Session, product_slug: str, tier: str) -> ProductEntitlement | None:
    return session.scalar(
        select(ProductEntitlement).where(
            ProductEntitlement.product_slug == product_slug,
            ProductEntitlement.tier == tier.upper(),
        )
    )


def evaluate_history_window(
    *,
    product_slug: str,
    tier: str,
    available_start: date | None,
    available_end: date | None,
    requested_start: date | None,
    requested_end: date | None,
    history_years: int | None = None,
    as_of: date | None = None,
) -> EntitlementDecision:
    as_of = as_of or datetime.now(timezone.utc).date()
    years = history_years if history_years is not None else history_years_for_tier(tier)
    entitled_start = as_of - timedelta(days=365 * years)
    entitled_end = available_end or as_of
    if available_start and entitled_start < available_start:
        entitled_start = available_start
    too_early = requested_start is not None and requested_start < entitled_start
    message = None
    if too_early:
        message = (
            f"Requested history exceeds your {years}-year access window. "
            f"Permitted earliest date is {entitled_start.isoformat()}."
        )
    return EntitlementDecision(
        tier=tier.upper(),
        product_slug=product_slug,
        history_years=years,
        available_history_start=available_start,
        available_history_end=available_end,
        entitled_history_start=entitled_start,
        entitled_history_end=entitled_end,
        requested_start=requested_start,
        requested_end=requested_end,
        permitted=not too_early,
        message=message,
    )


def enforce_or_raise(decision: EntitlementDecision) -> None:
    if decision.permitted:
        return
    raise HTTPException(
        status_code=403,
        detail={
            "error": "history_window_exceeded",
            "message": decision.message,
            "plan": decision.tier,
            "requested_start": decision.requested_start.isoformat() if decision.requested_start else None,
            "requested_end": decision.requested_end.isoformat() if decision.requested_end else None,
            "permitted_earliest_date": decision.entitled_history_start.isoformat(),
            "available_history_start": (
                decision.available_history_start.isoformat() if decision.available_history_start else None
            ),
            "upgrade_available": decision.tier == "FREE",
        },
    )


def entitlement_metadata(decision: EntitlementDecision) -> dict:
    return {
        "access": {
            "history_limit_years": decision.history_years,
            "plan": decision.tier.lower(),
        },
        "available_history_start": (
            decision.available_history_start.isoformat() if decision.available_history_start else None
        ),
        "entitled_history_start": decision.entitled_history_start.isoformat(),
        "requested_start": decision.requested_start.isoformat() if decision.requested_start else None,
        "requested_end": decision.requested_end.isoformat() if decision.requested_end else None,
    }
