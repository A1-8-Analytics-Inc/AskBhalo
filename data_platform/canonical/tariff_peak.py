"""Product 30 tariff-peak hourly alignment. Not customer CT650."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.ingestion.sources.ieso.ttdc_parser import (
    ParsedTtdcReport,
    adjustment_mw,
    adjustment_pct,
    distance_from_peak_mw,
    distance_from_peak_pct,
    kw_to_mw,
)
from data_platform.models.track_b1 import CuratedTransmissionTariffPeakHourly, StandardizedIesoTtdcHourly

FORMULA_VERSION = "1.0.0"


def persist_ttdc_rows(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedTtdcReport,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in parsed.peak_rows + parsed.hourly_rows:
        quantity_kw = row["quantity_kw"]
        session.execute(
            insert(StandardizedIesoTtdcHourly)
            .values(
                source_dataset_id=dataset_id,
                source_ingestion_id=ingestion_id,
                source_report_version_id=version_id,
                raw_artifact_id=raw_artifact_id,
                status=parsed.status,
                row_kind=row["row_kind"],
                trading_date=row["trading_date"],
                hour_ending=row["hour_ending"],
                quantity_kw=quantity_kw,
                system_demand_mw=kw_to_mw(quantity_kw),
                report_type=row["report_type"],
                publication_timestamp=parsed.published_at,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_std_ieso_ttdc_hourly_grain")
        )
        count += 1
    session.flush()
    rematerialize_product_30(session)
    return count


def rematerialize_product_30(session: Session) -> int:
    hourly = list(
        session.scalars(
            select(StandardizedIesoTtdcHourly).where(StandardizedIesoTtdcHourly.row_kind == "HOURLY")
        ).all()
    )
    by_key: dict[tuple, dict] = defaultdict(dict)
    for row in hourly:
        slot = by_key[(row.trading_date, row.hour_ending)]
        slot["year_month"] = f"{row.trading_date.year:04d}{row.trading_date.month:02d}"
        if row.status == "PRELIMINARY":
            slot["preliminary_system_demand_mw"] = float(row.system_demand_mw) if row.system_demand_mw is not None else None
        elif row.status == "FINAL":
            slot["final_system_demand_mw"] = float(row.system_demand_mw) if row.system_demand_mw is not None else None
    monthly_peaks: dict[str, float] = {}
    for (trading_date, hour), values in by_key.items():
        year_month = values["year_month"]
        final_mw = values.get("final_system_demand_mw")
        if final_mw is None:
            continue
        monthly_peaks[year_month] = max(monthly_peaks.get(year_month, final_mw), final_mw)
    ranked: dict[str, list[tuple]] = defaultdict(list)
    for (trading_date, hour), values in by_key.items():
        final_mw = values.get("final_system_demand_mw")
        if final_mw is None:
            continue
        ranked[values["year_month"]].append((final_mw, trading_date, hour))
    rank_map = {}
    for year_month, items in ranked.items():
        items.sort(key=lambda item: (-item[0], item[1], item[2]))
        for index, (_mw, trading_date, hour) in enumerate(items, start=1):
            rank_map[(trading_date, hour)] = index
    now = datetime.now(timezone.utc)
    count = 0
    for (trading_date, hour), values in by_key.items():
        prelim = values.get("preliminary_system_demand_mw")
        final = values.get("final_system_demand_mw")
        adj = adjustment_mw(final, prelim)
        peak = monthly_peaks.get(values["year_month"])
        distance = distance_from_peak_mw(peak, final)
        payload = dict(
            trading_date=trading_date,
            hour_ending=hour,
            year_month=values["year_month"],
            preliminary_system_demand_mw=prelim,
            final_system_demand_mw=final,
            preliminary_to_final_adjustment_mw=adj,
            adjustment_pct=adjustment_pct(adj, prelim),
            final_monthly_peak_mw=peak,
            peak_hour_rank=rank_map.get((trading_date, hour)),
            distance_from_monthly_peak_mw=distance,
            distance_from_monthly_peak_pct=distance_from_peak_pct(distance, peak),
            is_final_monthly_peak=bool(final is not None and peak is not None and final == peak),
            formula_version=FORMULA_VERSION,
            quality_status="validated",
            created_at=now,
        )
        session.execute(
            insert(CuratedTransmissionTariffPeakHourly)
            .values(payload)
            .on_conflict_do_update(
                constraint="uq_cur_ttdc_hourly_grain",
                set_={key: payload[key] for key in payload if key not in {"trading_date", "hour_ending"}},
            )
        )
        count += 1
    session.flush()
    return count
