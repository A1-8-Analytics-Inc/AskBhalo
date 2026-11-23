"""Increment 02.1 product semantics: maturity, coverage, and dependency activation.

Health is operational trust. Coverage is how much of the intended product exists.
Maturity is the published contract's readiness. Planned assets never degrade health.
"""

from __future__ import annotations

from dataclasses import dataclass

PRODUCT_MATURITY = ("DRAFT", "ALPHA", "BETA", "GA", "DEPRECATED")
PRODUCT_COVERAGE = ("MINIMAL", "BASELINE", "PARTIAL", "EXTENDED", "TARGET_COMPLETE")
PRODUCT_HEALTH = ("healthy", "degraded", "stale", "failed", "unknown")
ASSET_LIFECYCLE = ("PLANNED", "DEVELOPMENT", "ACTIVE", "DEPRECATED", "RETIRED")
DEPENDENCY_LIFECYCLE = ("PLANNED", "ACTIVE", "DEPRECATED")
DEPENDENCY_ROLES = ("PRIMARY", "SUPPORTING", "HISTORICAL", "REFERENCE", "VALIDATION", "OPTIONAL")
RELATIONSHIP_KINDS = ("DEPENDENCY", "RELATED")

CURRENT_RELEASE_SCOPE = (
    "Ontario hourly actual demand; Market demand; daily, monthly, and annual derived actual-demand metrics."
)

CURRENT_RELEASE_METRICS = frozenset(
    {
        "ontario_electricity_demand",
        "market_demand",
        "daily_peak_demand",
        "daily_minimum_demand",
        "daily_average_demand",
        "daily_load_factor",
        "monthly_peak_demand",
        "annual_peak_demand",
        "demand_growth_yoy_pct",
        "monthly_load_factor",
    }
)

FUTURE_PRODUCT_METRICS = frozenset(
    {
        "day_ahead_forecast_demand",
        "predispatch_forecast_demand",
    }
)

RELATED_FAMILY_METRICS = frozenset(
    {
        "fsa_electricity_consumption",
        "industrial_load_by_sector",
    }
)


@dataclass(frozen=True)
class DependencyActivation:
    role: str
    lifecycle: str
    required_for_current_release: bool
    relationship_kind: str
    participates_in_health: bool
    criticality: str
    notes: str | None = None


def normalize_token(value: str | None, default: str) -> str:
    return (value or default).strip().upper()


def asset_participates_in_health(asset) -> bool:
    lifecycle = normalize_token(getattr(asset, "lifecycle", None), "PLANNED")
    in_contract = bool(getattr(asset, "in_current_contract", False))
    status = (getattr(asset, "status", None) or "").lower()
    if lifecycle != "ACTIVE":
        return False
    if not in_contract and status != "published":
        return False
    return in_contract or status == "published"


def coverage_from_assets(assets: list) -> str:
    """Coverage of *this* product's intended scope, not sister-family products."""
    active_contract = [a for a in assets if asset_participates_in_health(a)]
    forecasts = [
        a
        for a in assets
        if (getattr(a, "measurement_type", "") or "").upper() == "FORECAST"
    ]
    forecast_active = [a for a in forecasts if normalize_token(getattr(a, "lifecycle", None), "PLANNED") == "ACTIVE"]
    if not active_contract:
        return "MINIMAL"
    if forecast_active:
        return "EXTENDED"
    if forecasts:
        return "BASELINE"
    return "BASELINE"
