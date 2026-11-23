"""C08 intertie physical assets: hourly schedules, 5-minute flows, directional limits."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.ingestion.sources.ieso.intertie_sched_limits_parser import ParsedIntertieSchedLimits
from data_platform.ingestion.sources.ieso.intertie_schedule_flow_parser import ParsedIntertieScheduleFlow
from data_platform.models.track_b1 import (
    RefIntertie,
    StandardizedIesoIntertieFlow5min,
    StandardizedIesoIntertieLimit,
    StandardizedIesoIntertieScheduleHourly,
)


def _ensure_intertie(session: Session, *, source_family: str, source_name: str) -> None:
    existing = session.scalar(
        select(RefIntertie).where(
            RefIntertie.source_family == source_family,
            RefIntertie.source_intertie_name == source_name,
        )
    )
    if existing is None:
        session.add(
            RefIntertie(
                intertie_id=f"{source_family}:{source_name}",
                source_family=source_family,
                source_intertie_name=source_name,
                mapping_status="UNMAPPED",
            )
        )
        session.flush()


def persist_intertie_schedule_flow(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedIntertieScheduleFlow,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in parsed.schedules:
        _ensure_intertie(session, source_family="intertie_schedule_flow", source_name=row["intertie_zone_name"])
        session.execute(
            insert(StandardizedIesoIntertieScheduleHourly)
            .values(
                source_dataset_id=dataset_id,
                source_ingestion_id=ingestion_id,
                source_report_version_id=version_id,
                raw_artifact_id=raw_artifact_id,
                market_date=parsed.market_date,
                hour_ending=row["hour_ending"],
                intertie_zone_name=row["intertie_zone_name"],
                scheduled_import_mw=row["scheduled_import_mw"],
                scheduled_export_mw=row["scheduled_export_mw"],
                net_schedule_mw=row["net_schedule_mw"],
                recomputed_net_schedule_mw=row["recomputed_net_schedule_mw"],
                publication_timestamp=parsed.created_at,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_std_ieso_intertie_schedule_hourly_grain")
        )
        count += 1
    for row in parsed.flows:
        _ensure_intertie(session, source_family="intertie_schedule_flow", source_name=row["intertie_zone_name"])
        session.execute(
            insert(StandardizedIesoIntertieFlow5min)
            .values(
                source_dataset_id=dataset_id,
                source_ingestion_id=ingestion_id,
                source_report_version_id=version_id,
                raw_artifact_id=raw_artifact_id,
                market_date=parsed.market_date,
                hour_ending=row["hour_ending"],
                interval_number=row["interval_number"],
                intertie_zone_name=row["intertie_zone_name"],
                actual_flow_mw=row["actual_flow_mw"],
                publication_timestamp=parsed.created_at,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_std_ieso_intertie_flow_5min_grain")
        )
        count += 1
    return count


def persist_intertie_limits(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedIntertieSchedLimits,
    source_family: str,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in parsed.rows:
        _ensure_intertie(session, source_family=source_family, source_name=row["intertie_zone_name"])
        session.execute(
            insert(StandardizedIesoIntertieLimit)
            .values(
                source_dataset_id=dataset_id,
                source_ingestion_id=ingestion_id,
                source_report_version_id=version_id,
                raw_artifact_id=raw_artifact_id,
                source_family=source_family,
                grain=parsed.grain,
                delivery_date=parsed.delivery_date,
                hour_ending=row["hour_ending"] if row["hour_ending"] is not None else parsed.delivery_hour,
                interval_number=row["interval_number"] if row["interval_number"] is not None else 0,
                intertie_zone_name=row["intertie_zone_name"],
                price_type=row["price_type"],
                limit_mw=row["limit_mw"],
                flag=row["flag"],
                publication_timestamp=parsed.created_at,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_std_ieso_intertie_limit_grain")
        )
        count += 1
    return count
