"""Materialize C01 Adequacy vintages and Product 1–4 evaluation fields."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.canonical.demand_actual import forecast_improvement_mw
from data_platform.ingestion.sources.ieso.adequacy_parser import FORMULA_VERSION, ParsedAdequacyReport
from data_platform.models.forecast import CuratedDemandActualHourly, SourceReportVersion
from data_platform.models.track_a import CuratedDemandForecastHourlyVintage, StandardizedIesoAdequacyHourly


def persist_adequacy_hours(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedAdequacyReport,
    geography_id,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for hour in parsed.hours:
        std = {
            "source_dataset_id": dataset_id,
            "source_ingestion_id": ingestion_id,
            "source_report_version_id": version_id,
            "raw_artifact_id": raw_artifact_id,
            "delivery_date": hour["delivery_date"],
            "hour_ending": hour["hour_ending"],
            "forecast_created_at": hour["forecast_created_at"],
            "forecast_lead_hours": hour["forecast_lead_hours"],
            "interval_start_local": hour["interval_start_local"],
            "interval_end_local": hour["interval_end_local"],
            "forecast_ontario_demand_mw": hour["forecast_ontario_demand_mw"],
            "forecast_average_demand_mw": hour["forecast_average_demand_mw"],
            "forecast_peak_demand_mw": hour["forecast_peak_demand_mw"],
            "forecast_peak_applicability": hour["forecast_peak_applicability"],
            "wind_embedded_forecast_mw": hour["wind_embedded_forecast_mw"],
            "solar_embedded_forecast_mw": hour["solar_embedded_forecast_mw"],
            "forecast_total_supply_mw": hour["forecast_total_supply_mw"],
            "forecast_total_requirement_mw": hour["forecast_total_requirement_mw"],
            "forecast_capacity_excess_shortfall_mw": hour["forecast_capacity_excess_shortfall_mw"],
            "forecast_energy_capacity_excess_shortfall_mwh": hour["forecast_energy_capacity_excess_shortfall_mwh"],
            "qa_capacity_excess_shortfall_mw": hour["qa_capacity_excess_shortfall_mw"],
            "qa_capacity_excess_shortfall_variance_mw": hour["qa_capacity_excess_shortfall_variance_mw"],
            "quality_status": hour["quality_status"],
            "created_at": now,
        }
        session.execute(
            insert(StandardizedIesoAdequacyHourly)
            .values(std)
            .on_conflict_do_nothing(constraint="uq_std_ieso_adequacy_hourly_grain")
        )
        curated = {
            "geography_id": geography_id,
            "source_dataset_id": dataset_id,
            "source_report_version_id": version_id,
            "raw_artifact_id": raw_artifact_id,
            "delivery_date": hour["delivery_date"],
            "hour_ending": hour["hour_ending"],
            "forecast_created_at": hour["forecast_created_at"],
            "forecast_lead_hours": hour["forecast_lead_hours"],
            "interval_start_local": hour["interval_start_local"],
            "interval_end_local": hour["interval_end_local"],
            "forecast_ontario_demand_mw": hour["forecast_ontario_demand_mw"],
            "forecast_average_demand_mw": hour["forecast_average_demand_mw"],
            "forecast_peak_demand_mw": hour["forecast_peak_demand_mw"],
            "forecast_peak_applicability": hour["forecast_peak_applicability"],
            "wind_embedded_forecast_mw": hour["wind_embedded_forecast_mw"],
            "solar_embedded_forecast_mw": hour["solar_embedded_forecast_mw"],
            "forecast_total_supply_mw": hour["forecast_total_supply_mw"],
            "forecast_total_requirement_mw": hour["forecast_total_requirement_mw"],
            "forecast_capacity_excess_shortfall_mw": hour["forecast_capacity_excess_shortfall_mw"],
            "forecast_energy_capacity_excess_shortfall_mwh": hour["forecast_energy_capacity_excess_shortfall_mwh"],
            "qa_capacity_excess_shortfall_mw": hour["qa_capacity_excess_shortfall_mw"],
            "qa_capacity_excess_shortfall_variance_mw": hour["qa_capacity_excess_shortfall_variance_mw"],
            "quality_status": hour["quality_status"],
            "formula_version": FORMULA_VERSION,
            "created_at": now,
        }
        session.execute(
            insert(CuratedDemandForecastHourlyVintage)
            .values(curated)
            .on_conflict_do_nothing(constraint="uq_cur_demand_forecast_hourly_vintage_grain")
        )
        count += 1
    return count


def relink_forecast_vintages(session: Session, delivery_date, hour_ending: int | None = None) -> int:
    """Sequence vintages by publisher CreatedAt, not ingestion time."""
    stmt = select(CuratedDemandForecastHourlyVintage).where(
        CuratedDemandForecastHourlyVintage.delivery_date == delivery_date
    )
    if hour_ending is not None:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.hour_ending == hour_ending)
    rows = list(session.scalars(stmt).all())
    groups: dict[int, list[CuratedDemandForecastHourlyVintage]] = defaultdict(list)
    for row in rows:
        groups[row.hour_ending].append(row)
    touched = 0
    for hour, items in groups.items():
        items.sort(key=lambda item: (item.forecast_created_at, str(item.source_report_version_id)))
        first = items[0] if items else None
        latest = items[-1] if items else None
        last_pre = None
        for item in items:
            if item.forecast_created_at < item.interval_start_local:
                last_pre = item
        previous = None
        for index, item in enumerate(items, start=1):
            item.vintage_sequence = index
            item.is_first_vintage = item is first
            item.is_latest_vintage = item is latest
            item.is_last_pre_delivery = item is last_pre
            item.previous_average_forecast_mw = previous.forecast_average_demand_mw if previous else None
            item.previous_peak_forecast_mw = previous.forecast_peak_demand_mw if previous else None
            item.first_average_forecast_mw = first.forecast_average_demand_mw if first else None
            item.first_peak_forecast_mw = first.forecast_peak_demand_mw if first else None
            item.latest_average_forecast_mw = latest.forecast_average_demand_mw if latest else None
            item.latest_peak_forecast_mw = latest.forecast_peak_demand_mw if latest else None
            item.last_pre_delivery_average_forecast_mw = (
                last_pre.forecast_average_demand_mw if last_pre else None
            )
            item.last_pre_delivery_peak_forecast_mw = last_pre.forecast_peak_demand_mw if last_pre else None
            previous = item
            touched += 1
    return touched


def evaluation_state(forecast: CuratedDemandForecastHourlyVintage, actual: CuratedDemandActualHourly | None) -> str:
    now = datetime.now(timezone.utc)
    if forecast.interval_end_local > now and actual is None:
        return "FORECAST_PENDING_ACTUAL"
    if actual is None:
        return "ACTUAL_MISSING"
    if actual.actual_completeness_status == "COMPLETE" and actual.publishable:
        return "EVALUATED_COMPLETE"
    return "EVALUATED_PARTIAL"


def actual_for(session: Session, delivery_date, hour_ending: int) -> CuratedDemandActualHourly | None:
    return session.scalar(
        select(CuratedDemandActualHourly).where(
            CuratedDemandActualHourly.market_date == delivery_date,
            CuratedDemandActualHourly.hour_ending == hour_ending,
        )
    )


def revision_improvement(first: float | None, last_pre: float | None, actual: float | None) -> float | None:
    if first is None or last_pre is None or actual is None:
        return None
    return forecast_improvement_mw(first, last_pre, actual)
