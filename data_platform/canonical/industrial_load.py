"""Industrial monthly supporting asset for Product 6."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from calendar import monthrange

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.ingestion.sources.ieso.industrial_parser import mom_growth_pct, sector_share_pct
from data_platform.models.forecast import CuratedDemandActualHourly
from data_platform.models.track_a import CuratedIndustrialLoadSectorMonthly, StandardizedIesoIndustrialHourly


def persist_industrial_hours(
    session: Session, *, dataset_id, ingestion_id, version_id, raw_artifact_id, hours: list[dict]
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in hours:
        payload = {
            "source_dataset_id": dataset_id,
            "source_ingestion_id": ingestion_id,
            "source_report_version_id": version_id,
            "raw_artifact_id": raw_artifact_id,
            "report_month": row["report_month"],
            "delivery_date": row["delivery_date"],
            "hour_ending": row["hour_ending"],
            "sector_id": row["sector_id"],
            "sector_name": row["sector_name"],
            "source_field": row["source_field"],
            "aggregation_role": row["aggregation_role"],
            "reported_load_mwh": row["reported_load_mwh"],
            "population_scope": row["population_scope"],
            "naics_context": row["naics_context"],
            "created_at": now,
        }
        session.execute(
            insert(StandardizedIesoIndustrialHourly)
            .values(payload)
            .on_conflict_do_nothing(constraint="uq_std_ieso_industrial_hourly_grain")
        )
        count += 1
    return count


def _previous_month(year_month: str) -> str:
    year = int(year_month[0:4])
    month = int(year_month[4:6])
    if month == 1:
        return f"{year - 1}12"
    return f"{year}{month - 1:02d}"


def _month_bounds(year_month: str) -> tuple[date, date]:
    year = int(year_month[0:4])
    month = int(year_month[4:6])
    start = date(year, month, 1)
    end = date(year, month, monthrange(year, month)[1])
    return start, end


def ontario_demand_month_energy(session: Session, year_month: str) -> tuple[float | None, str]:
    start, end = _month_bounds(year_month)
    rows = list(
        session.scalars(
            select(CuratedDemandActualHourly).where(
                CuratedDemandActualHourly.market_date >= start,
                CuratedDemandActualHourly.market_date <= end,
            )
        ).all()
    )
    if not rows:
        return None, "ACTUAL_MISSING"
    expected_hours = (end - start).days + 1
    expected_hours *= 24
    complete = [row for row in rows if row.publishable and row.ontario_demand_mwh is not None]
    if len(complete) < expected_hours:
        return None, "INCOMPLETE"
    return float(sum(float(row.ontario_demand_mwh) for row in complete)), "COMPLETE"


def materialize_industrial_monthly(session: Session, year_month: str) -> int:
    rows = list(
        session.scalars(
            select(StandardizedIesoIndustrialHourly).where(StandardizedIesoIndustrialHourly.report_month == year_month)
        ).all()
    )
    if not rows:
        return 0
    grouped: dict[str, list[StandardizedIesoIndustrialHourly]] = defaultdict(list)
    for row in rows:
        grouped[row.sector_id].append(row)
    leaf_total = 0.0
    monthly: dict[str, dict] = {}
    for sector_id, items in grouped.items():
        sample = items[0]
        total = sum(float(item.reported_load_mwh or 0) for item in items if item.reported_load_mwh is not None)
        monthly[sector_id] = {
            "source_dataset_id": sample.source_dataset_id,
            "source_report_version_id": sample.source_report_version_id,
            "raw_artifact_id": sample.raw_artifact_id,
            "year_month": year_month,
            "sector_id": sector_id,
            "sector_name": sample.sector_name,
            "aggregation_role": sample.aggregation_role,
            "reported_load_mwh": total,
            "population_scope": sample.population_scope,
            "naics_context": sample.naics_context,
        }
        if sample.aggregation_role == "LEAF_SECTOR":
            leaf_total += total
    demand_mwh, demand_status = ontario_demand_month_energy(session, year_month)
    prev_month = _previous_month(year_month)
    prev_rows = {
        row.sector_id: row
        for row in session.scalars(
            select(CuratedIndustrialLoadSectorMonthly).where(CuratedIndustrialLoadSectorMonthly.year_month == prev_month)
        ).all()
    }
    prev_demand = None
    if prev_rows:
        any_prev = next(iter(prev_rows.values()))
        prev_demand = float(any_prev.ontario_demand_mwh) if any_prev.ontario_demand_mwh is not None else None
    demand_mom = mom_growth_pct(demand_mwh, prev_demand)
    now = datetime.now(timezone.utc)
    count = 0
    for sector_id, payload in monthly.items():
        share = (
            sector_share_pct(payload["reported_load_mwh"], leaf_total)
            if payload["aggregation_role"] == "LEAF_SECTOR"
            else None
        )
        previous = prev_rows.get(sector_id)
        prev_mwh = float(previous.reported_load_mwh) if previous and previous.reported_load_mwh is not None else None
        sector_mom = mom_growth_pct(payload["reported_load_mwh"], prev_mwh)
        relative = None if sector_mom is None or demand_mom is None else sector_mom - demand_mom
        record = {
            **payload,
            "sector_share_pct": share,
            "sector_mom_growth_pct": sector_mom,
            "ontario_demand_mwh": demand_mwh if demand_status == "COMPLETE" else None,
            "ontario_demand_completeness": demand_status,
            "ontario_demand_mom_growth_pct": demand_mom if demand_status == "COMPLETE" else None,
            "relative_growth_differential_pct": relative if demand_status == "COMPLETE" else None,
            "quality_status": "validated",
            "created_at": now,
        }
        session.execute(
            insert(CuratedIndustrialLoadSectorMonthly)
            .values(record)
            .on_conflict_do_update(
                constraint="uq_cur_industrial_load_sector_monthly_grain",
                set_={
                    key: record[key]
                    for key in record
                    if key not in {"year_month", "sector_id", "source_dataset_id"}
                },
            )
        )
        count += 1
    return count
