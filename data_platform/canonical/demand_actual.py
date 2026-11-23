"""Derive C01 hourly actual Ontario Demand from RT 5-minute observations.

Publication history and market-interval identity are separate.

Canonical natural key for a governed RT Ontario Demand observation:

    (geography_id, market_date, hour_ending, interval_number)

Multiple SourceReportVersion rows may observe the same market five-minute
interval (dated file, _vN revision, current pointer). Those versions are
retained. The hourly actual selects one certified observation per identity.

Certified observation: latest ``report_created_at``, then ``retrieved_at``.

Standard hour expected identity set: interval_number 1..12.
``count >= 12`` is not sufficient for COMPLETE.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.governance.classifications import mw_intervals_to_mwh
from data_platform.ingestion.sources.ieso.time_model import hour_ending_to_intervals
from data_platform.ingestion.sources.ieso.totals_parser import realtime_interval_bounds
from data_platform.models.forecast import CuratedDemandActualHourly, CuratedRealtimeInterval, SourceReportVersion

EXPECTED_RT_INTERVALS = 12
EXPECTED_INTERVAL_NUMBERS = frozenset(range(1, EXPECTED_RT_INTERVALS + 1))
COMPLETENESS_FOR_PUBLISH = 12
INTERVAL_SELECTION_CONTRACT = "rt_ontario_demand_unique_interval"
INTERVAL_SELECTION_VERSION = "1.1.0"

COMPLETE = "COMPLETE"
INCOMPLETE = "INCOMPLETE"
EXCESS_INTERVALS = "EXCESS_INTERVALS"
DUPLICATE_INTERVALS = "DUPLICATE_INTERVALS"
SOURCE_ANOMALY = "SOURCE_ANOMALY"
UNKNOWN = "UNKNOWN"

COMPLETENESS_STATUSES = (
    COMPLETE,
    INCOMPLETE,
    EXCESS_INTERVALS,
    DUPLICATE_INTERVALS,
    SOURCE_ANOMALY,
    UNKNOWN,
)


def market_interval_key(row) -> tuple:
    """Natural key of one market five-minute interval. Not a publication version."""
    return (row.market_date, int(row.hour_ending), int(row.interval_number))


def _aware(value: datetime | None) -> datetime:
    if value is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _publication_rank(row) -> tuple:
    return (
        _aware(getattr(row, "report_created_at", None)),
        _aware(getattr(row, "retrieved_at", None)),
        1 if getattr(row, "is_latest_known_version", False) else 0,
        _aware(getattr(row, "created_at", None)),
    )


def _is_valid(item) -> bool:
    return item.ontario_demand_mw is not None and item.quality_status not in {"rejected", "invalid"}


def select_certified_intervals(items: list) -> tuple[list, dict]:
    """One certified observation per market interval identity. History is not dropped."""
    by_identity: dict[int, list] = defaultdict(list)
    same_version_duplicate = False
    for item in items:
        by_identity[int(item.interval_number)].append(item)
    selected = []
    duplicate_identities = 0
    for number, candidates in sorted(by_identity.items()):
        if len(candidates) > 1:
            duplicate_identities += 1
            version_ids = {getattr(row, "source_report_version_id", None) for row in candidates}
            if len(version_ids) == 1:
                same_version_duplicate = True
        selected.append(max(candidates, key=_publication_rank))
    return selected, {
        "publication_history_count": len(items),
        "unique_interval_count": len(selected),
        "duplicate_identities": duplicate_identities,
        "same_version_duplicate": same_version_duplicate,
    }


def classify_hourly_completeness(selected: list, diagnostic: dict) -> str:
    numbers = {int(item.interval_number) for item in selected}
    extra = numbers - EXPECTED_INTERVAL_NUMBERS
    missing = EXPECTED_INTERVAL_NUMBERS - numbers
    if not selected:
        return UNKNOWN
    if diagnostic.get("same_version_duplicate") and extra:
        return DUPLICATE_INTERVALS
    if extra:
        return EXCESS_INTERVALS
    if diagnostic.get("same_version_duplicate") and missing:
        return DUPLICATE_INTERVALS
    if missing:
        return INCOMPLETE
    if numbers != EXPECTED_INTERVAL_NUMBERS:
        return SOURCE_ANOMALY
    if not _interval_bounds_match(selected):
        return SOURCE_ANOMALY
    if diagnostic.get("same_version_duplicate"):
        return DUPLICATE_INTERVALS
    return COMPLETE


def _interval_bounds_match(selected: list) -> bool:
    for item in selected:
        number = int(item.interval_number)
        if number not in EXPECTED_INTERVAL_NUMBERS:
            return False
        try:
            expected = realtime_interval_bounds(item.market_date, int(item.hour_ending), number)
        except (TypeError, ValueError):
            return False
        observed = getattr(item, "interval_start_local", None)
        if observed is None:
            return False
        if _aware(observed).astimezone(timezone.utc) != _aware(expected["interval_start_local"]).astimezone(timezone.utc):
            return False
    return True


def aggregate_intervals(rows: list) -> list[dict]:
    groups: dict[tuple, list] = defaultdict(list)
    for row in rows:
        groups[(row.geography_id, row.market_date, row.hour_ending)].append(row)
    out = []
    for (geo, market_date, hour_ending), items in groups.items():
        selected, diagnostic = select_certified_intervals(items)
        valid = [item for item in selected if _is_valid(item)]
        status = classify_hourly_completeness(valid, diagnostic)
        values = [float(item.ontario_demand_mw) for item in valid]
        count = len(valid)
        complete = status == COMPLETE and count == COMPLETENESS_FOR_PUBLISH
        hour = hour_ending_to_intervals(market_date, int(hour_ending))
        out.append(
            {
                "geography_id": geo,
                "market_date": market_date,
                "hour_ending": hour_ending,
                "interval_start_local": hour["interval_start_local"],
                "interval_end_local": hour["interval_end_local"],
                "actual_average_demand_mw": (sum(values) / count) if values else None,
                "actual_peak_demand_mw": max(values) if values else None,
                "ontario_demand_mwh": mw_intervals_to_mwh(values) if values else None,
                "actual_interval_count": count,
                "expected_interval_count": EXPECTED_RT_INTERVALS,
                "actual_completeness_status": status,
                "aggregation_status": "PUBLISHABLE" if complete else "RETAINED_UNPUBLISHED",
                "quality_status": "validated" if complete else status.lower(),
                "publishable": complete,
                "source_dataset_id": items[0].source_dataset_id,
            }
        )
    return out


def materialize_demand_actual_hourly(session: Session, *, market_date=None, hour_ending=None) -> int:
    stmt = select(CuratedRealtimeInterval)
    if market_date is not None:
        stmt = stmt.where(CuratedRealtimeInterval.market_date == market_date)
    if hour_ending is not None:
        stmt = stmt.where(CuratedRealtimeInterval.hour_ending == hour_ending)
    rows = list(session.scalars(stmt).all())
    version_ids = {row.source_report_version_id for row in rows if row.source_report_version_id}
    versions = {}
    if version_ids:
        versions = {
            row.id: row
            for row in session.scalars(
                select(SourceReportVersion).where(SourceReportVersion.id.in_(version_ids))
            ).all()
        }
    for row in rows:
        version = versions.get(row.source_report_version_id)
        if version is None:
            continue
        row.report_created_at = version.report_created_at
        row.retrieved_at = version.retrieved_at
    payloads = aggregate_intervals(rows)
    now = datetime.now(timezone.utc)
    count = 0
    for payload in payloads:
        payload["created_at"] = now
        session.execute(
            insert(CuratedDemandActualHourly)
            .values(payload)
            .on_conflict_do_update(
                constraint="uq_cur_demand_actual_hourly_grain",
                set_={k: payload[k] for k in payload if k not in {"geography_id", "market_date", "hour_ending"}},
            )
        )
        count += 1
    return count


def forecast_improvement_mw(early_forecast: float, latest_forecast: float, actual: float) -> float:
    """Positive means the revision improved absolute accuracy. Sign is stored explicitly."""
    return abs(float(early_forecast) - float(actual)) - abs(float(latest_forecast) - float(actual))
