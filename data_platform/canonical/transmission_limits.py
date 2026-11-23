"""C09 transmission limit vintages and Product 28 capacity-impact materialization."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.ingestion.sources.ieso.tx_limits_parser import (
    FORMULA_VERSION,
    ParsedTxLimitsReport,
    capacity_reduction_mw,
    capacity_reduction_pct,
    negative_reduction_flag,
    remaining_capability_pct,
)
from data_platform.models.track_b1 import (
    CuratedTransmissionOutageCapacityImpact,
    RefTransmissionInterface,
    StandardizedIesoTxLimitInterface,
)


def persist_tx_limit_rows(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedTxLimitsReport,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in parsed.rows:
        payload = dict(
            source_dataset_id=dataset_id,
            source_ingestion_id=ingestion_id,
            source_report_version_id=version_id,
            raw_artifact_id=raw_artifact_id,
            source_family=parsed.source_family,
            outage_horizon=parsed.outage_horizon,
            publication_timestamp=parsed.created_at,
            date_range_start=parsed.date_range_start,
            date_range_end=parsed.date_range_end,
            transmission_facility=row["transmission_facility"],
            interface_name=row["interface_name"],
            interface_code=row["interface_code"],
            issue_date=row["issue_date"],
            start_date=row["start_date"],
            end_date=row["end_date"],
            operating_limit_mw=row["operating_limit_mw"],
            comments=row["comments"],
            created_at=now,
        )
        session.execute(
            insert(StandardizedIesoTxLimitInterface)
            .values(payload)
            .on_conflict_do_nothing(constraint="uq_std_ieso_tx_limit_interface_grain")
        )
        _ensure_interface(
            session,
            interface_name=row["interface_name"],
            interface_code=row["interface_code"],
            transmission_facility=row["transmission_facility"],
        )
        count += 1
    return count


def _ensure_interface(session: Session, *, interface_name: str, interface_code, transmission_facility) -> None:
    existing = session.scalar(
        select(RefTransmissionInterface).where(RefTransmissionInterface.interface_name == interface_name)
    )
    if existing is None:
        session.add(
            RefTransmissionInterface(
                interface_name=interface_name,
                interface_code=interface_code,
                transmission_facility=transmission_facility,
                identity_status="PUBLISHED_EXACT",
            )
        )
        session.flush()


def _ais_for(session: Session, interface_name: str, as_of, start, end):
    rows = list(
        session.scalars(
            select(StandardizedIesoTxLimitInterface)
            .where(
                StandardizedIesoTxLimitInterface.source_family == "all_in_service",
                StandardizedIesoTxLimitInterface.interface_name == interface_name,
                StandardizedIesoTxLimitInterface.publication_timestamp <= as_of,
            )
            .order_by(StandardizedIesoTxLimitInterface.publication_timestamp.desc())
        ).all()
    )
    for row in rows:
        if start is None or end is None:
            return row
        if row.start_date and row.end_date and row.start_date <= start and row.end_date >= start:
            return row
        if row.start_date and row.end_date and row.start_date <= end and row.end_date >= end:
            return row
    return rows[0] if rows else None


def rematerialize_product_28(session: Session) -> int:
    outages = list(
        session.scalars(
            select(StandardizedIesoTxLimitInterface).where(
                StandardizedIesoTxLimitInterface.source_family.in_(("outage_d0_2", "outage_d3_34"))
            )
        ).all()
    )
    now = datetime.now(timezone.utc)
    count = 0
    for row in outages:
        ais = _ais_for(session, row.interface_name, row.publication_timestamp, row.start_date, row.end_date)
        all_in = float(ais.operating_limit_mw) if ais is not None and ais.operating_limit_mw is not None else None
        outage = float(row.operating_limit_mw) if row.operating_limit_mw is not None else None
        reduction = capacity_reduction_mw(all_in, outage)
        lead = None
        if row.start_date is not None:
            lead = (row.start_date.date() - row.publication_timestamp.date()).days
        payload = dict(
            source_dataset_id=row.source_dataset_id,
            source_report_version_id=row.source_report_version_id,
            raw_artifact_id=row.raw_artifact_id,
            interface_name=row.interface_name,
            interface_code=row.interface_code,
            transmission_facility=row.transmission_facility,
            outage_horizon=row.outage_horizon,
            publication_timestamp=row.publication_timestamp,
            start_date=row.start_date,
            end_date=row.end_date,
            issue_date=row.issue_date,
            comments=row.comments,
            all_in_service_limit_mw=all_in,
            outage_limit_mw=outage,
            capacity_reduction_mw=reduction,
            capacity_reduction_pct=capacity_reduction_pct(reduction, all_in),
            remaining_capability_pct=remaining_capability_pct(outage, all_in),
            identity_match_status="MATCHED" if ais is not None else "UNMATCHED",
            quality_flag=negative_reduction_flag(reduction),
            formula_version=FORMULA_VERSION,
            quality_status="validated" if ais is not None else "unmatched",
            created_at=now,
        )
        session.execute(
            insert(CuratedTransmissionOutageCapacityImpact)
            .values(payload)
            .on_conflict_do_update(
                constraint="uq_cur_tx_outage_capacity_impact_grain",
                set_={
                    key: payload[key]
                    for key in payload
                    if key
                    not in {
                        "source_dataset_id",
                        "source_report_version_id",
                        "interface_name",
                        "start_date",
                        "end_date",
                        "outage_horizon",
                    }
                },
            )
        )
        count += 1
    session.flush()
    _relink_vintages(session)
    return count


def _relink_vintages(session: Session) -> None:
    rows = list(session.scalars(select(CuratedTransmissionOutageCapacityImpact)).all())
    groups: dict[tuple, list] = defaultdict(list)
    for row in rows:
        groups[(row.interface_name, row.start_date, row.end_date, row.outage_horizon)].append(row)
    for items in groups.values():
        items.sort(key=lambda item: (item.publication_timestamp, str(item.source_report_version_id)))
        first = items[0]
        latest = items[-1]
        previous = None
        for index, item in enumerate(items, start=1):
            item.vintage_sequence = index
            item.is_first_vintage = item is first
            item.is_latest_vintage = item is latest
            item.first_published_outage_limit_mw = first.outage_limit_mw
            item.latest_published_outage_limit_mw = latest.outage_limit_mw
            if previous is None:
                item.prior_published_outage_limit_mw = None
                item.limit_revision_mw = None
            else:
                item.prior_published_outage_limit_mw = previous.outage_limit_mw
                if item.outage_limit_mw is None or previous.outage_limit_mw is None:
                    item.limit_revision_mw = None
                else:
                    item.limit_revision_mw = float(item.outage_limit_mw) - float(previous.outage_limit_mw)
            previous = item
    session.flush()
