"""Enforceable prohibited-calculation registry helpers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

PROHIBITED_KEYS = (
    "da_total_load_rt_total_load_as_ontario_demand_forecast_error",
    "pd_total_load_rt_total_load_as_ontario_demand_forecast_error",
    "lfda_times_system_total_load_error_as_settlement_cost",
    "wind_solar_output_over_dispatchable_capability_as_utilization",
    "sum_industrial_sectors_as_total_directly_connected_load",
    "public_tr_prices_as_participant_ct104",
    "public_system_peak_as_participant_ct650",
)

ONTARIO_DEMAND_ERROR_FORECAST_SLUGS = {
    "ieso_day_ahead_total_load",
    "ieso_predispatch_total_load",
    "ieso_realtime_total_load",
    "day_ahead_forecast_demand",
    "predispatch_forecast_demand",
}

ONTARIO_DEMAND_ACTUAL_SLUGS = {
    "ontario_electricity_demand",
    "ieso_realtime_ontario_demand",
    "actual_average_demand_mw",
    "actual_peak_demand_mw",
}


def blocks_ontario_demand_forecast_error(forecast_slug: str, actual_slug: str) -> bool:
    if forecast_slug in ONTARIO_DEMAND_ERROR_FORECAST_SLUGS and actual_slug in ONTARIO_DEMAND_ACTUAL_SLUGS:
        return True
    if "total_load" in forecast_slug and "ontario_demand" in actual_slug.replace("electricity_", ""):
        return True
    return False


def is_calculation_prohibited(session: Session, key: str) -> bool:
    from data_platform.models.canonical import ProhibitedCalculation

    row = session.scalar(select(ProhibitedCalculation).where(ProhibitedCalculation.key == key))
    return row is not None and row.active


def capability_metrics_applicable(fuel_type: str) -> bool:
    from data_platform.governance.classifications import FUEL_CAPABILITY_APPLICABLE

    return (fuel_type or "").lower() in FUEL_CAPABILITY_APPLICABLE


def vg_forecast_metrics_applicable(fuel_type: str) -> bool:
    from data_platform.governance.classifications import FUEL_VG_FORECAST_APPLICABLE

    return (fuel_type or "").lower() in FUEL_VG_FORECAST_APPLICABLE


def source_blank_must_not_become_zero(source_value_status: str, value) -> bool:
    if source_value_status in {"BLANK", "SUPPRESSED_OR_NOT_PUBLISHED", "SOURCE_NA"}:
        return value not in (0, 0.0)
    return True
