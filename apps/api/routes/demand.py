from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from apps.api.schemas import (
    AnnualDemandRow,
    DailyDemandRow,
    Envelope,
    HourlyDemandRow,
    MonthlyDemandRow,
    Pagination,
)
from data_platform.models.catalog import DataProduct
from data_platform.models.curated import (
    CuratedElectricityDemandAnnual,
    CuratedElectricityDemandDaily,
    CuratedElectricityDemandHourly,
    CuratedElectricityDemandMonthly,
)
from data_platform.models.source import Publisher, SourceDataset, SourceIngestion
from data_platform.entitlement import enforce_or_raise, entitlement_metadata, evaluate_history_window, load_entitlement, resolve_caller

router = APIRouter(prefix="/energy/ontario/demand", tags=["IESO Operations"])
PRODUCT_SLUG = "energy.ontario.electricity_demand"


def _num(value) -> float:
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _load_factor(avg: float, peak: float) -> float | None:
    if peak == 0:
        return None
    return round(avg / peak, 6)


def _product_meta(db: Session) -> tuple[DataProduct, str, datetime | None, str]:
    product = db.scalar(select(DataProduct).where(DataProduct.slug == PRODUCT_SLUG))
    if product is None:
        raise HTTPException(status_code=404, detail="Ontario Electricity Demand product is not registered.")
    source_name = db.execute(
        select(Publisher.name)
        .join(SourceDataset, SourceDataset.publisher_id == Publisher.id)
        .where(SourceDataset.slug == "hourly_ontario_market_demand")
    ).scalar() or "Independent Electricity System Operator"
    last_quality = db.execute(
        select(func.max(CuratedElectricityDemandHourly.updated_at), func.max(CuratedElectricityDemandHourly.quality_status))
    ).one()
    return product, source_name, last_quality[0], last_quality[1] or "unknown"


def _envelope(db: Session, *, grain: str, frequency: str, data: list, pagination: Pagination | None) -> dict:
    product, source, retrieved, quality = _product_meta(db)
    return Envelope(
        product=product.name,
        product_slug=product.slug,
        product_version=product.version,
        source=source,
        retrieved_at=retrieved or datetime.now(timezone.utc),
        quality_status=quality,
        grain=grain,
        frequency=frequency,
        pagination=pagination,
        data=data,
    ).model_dump()


def _history_decision(db: Session, request: Request | None, start_date: date | None, end_date: date | None):
    product, *_rest = _product_meta(db)
    available = db.execute(
        select(
            func.min(CuratedElectricityDemandHourly.market_date),
            func.max(CuratedElectricityDemandHourly.market_date),
        )
    ).one()
    identity = resolve_caller(request)
    row = load_entitlement(db, product.slug, identity.plan)
    decision = evaluate_history_window(
        product_slug=product.slug,
        tier=identity.plan,
        available_start=available[0],
        available_end=available[1],
        requested_start=start_date,
        requested_end=end_date,
        history_years=row.history_years if row else None,
    )
    enforce_or_raise(decision)
    return decision


@router.get("/hourly")
def hourly(
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(168, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
) -> dict:
    decision = _history_decision(db, request, start_date, end_date)
    stmt = select(CuratedElectricityDemandHourly)
    count_stmt = select(func.count()).select_from(CuratedElectricityDemandHourly)
    stmt = stmt.where(CuratedElectricityDemandHourly.market_date >= decision.entitled_history_start)
    count_stmt = count_stmt.where(CuratedElectricityDemandHourly.market_date >= decision.entitled_history_start)
    if start_date:
        stmt = stmt.where(CuratedElectricityDemandHourly.market_date >= start_date)
        count_stmt = count_stmt.where(CuratedElectricityDemandHourly.market_date >= start_date)
    if end_date:
        stmt = stmt.where(CuratedElectricityDemandHourly.market_date <= end_date)
        count_stmt = count_stmt.where(CuratedElectricityDemandHourly.market_date <= end_date)
    total = db.scalar(count_stmt) or 0
    ordering = (
        (
            CuratedElectricityDemandHourly.market_date.desc(),
            CuratedElectricityDemandHourly.hour_ending.desc(),
        )
        if order == "desc"
        else (
            CuratedElectricityDemandHourly.market_date,
            CuratedElectricityDemandHourly.hour_ending,
        )
    )
    rows = db.scalars(stmt.order_by(*ordering).offset(offset).limit(limit)).all()
    data = [
        HourlyDemandRow(
            observation_id=str(row.observation_id),
            market_date=row.market_date,
            hour_ending=row.hour_ending,
            interval_start_local=row.interval_start_local,
            interval_end_local=row.interval_end_local,
            interval_start_utc=row.interval_start_utc,
            interval_end_utc=row.interval_end_utc,
            timezone=row.timezone,
            ontario_demand_mw=_num(row.ontario_demand_mw),
            market_demand_mw=_num(row.market_demand_mw),
            quality_status=row.quality_status,
            source_record_reference=row.source_record_reference,
            data_product_version=row.data_product_version,
        ).model_dump()
        for row in rows
    ]
    payload = _envelope(
        db,
        grain="hourly",
        frequency="hourly",
        data=data,
        pagination=Pagination(limit=limit, offset=offset, returned=len(data), total=total),
    )
    payload.update(entitlement_metadata(decision))
    return payload


@router.get("/daily")
def daily(
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(366, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    decision = _history_decision(db, request, start_date, end_date)
    stmt = select(CuratedElectricityDemandDaily).where(
        CuratedElectricityDemandDaily.market_date >= decision.entitled_history_start
    )
    count_stmt = select(func.count()).select_from(CuratedElectricityDemandDaily).where(
        CuratedElectricityDemandDaily.market_date >= decision.entitled_history_start
    )
    if start_date:
        stmt = stmt.where(CuratedElectricityDemandDaily.market_date >= start_date)
        count_stmt = count_stmt.where(CuratedElectricityDemandDaily.market_date >= start_date)
    if end_date:
        stmt = stmt.where(CuratedElectricityDemandDaily.market_date <= end_date)
        count_stmt = count_stmt.where(CuratedElectricityDemandDaily.market_date <= end_date)
    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(CuratedElectricityDemandDaily.market_date).offset(offset).limit(limit)
    ).all()
    data = [
        DailyDemandRow(
            market_date=row.market_date,
            hour_count=row.hour_count,
            ontario_demand_avg_mw=_num(row.ontario_demand_avg_mw),
            ontario_demand_peak_mw=_num(row.ontario_demand_peak_mw),
            ontario_demand_min_mw=_num(row.ontario_demand_min_mw),
            ontario_energy_mwh=_num(row.ontario_energy_mwh),
            ontario_peak_hour_ending=row.ontario_peak_hour_ending,
            ontario_load_factor=_load_factor(
                _num(row.ontario_demand_avg_mw), _num(row.ontario_demand_peak_mw)
            ),
            market_demand_avg_mw=_num(row.market_demand_avg_mw),
            market_demand_peak_mw=_num(row.market_demand_peak_mw),
            market_demand_min_mw=_num(row.market_demand_min_mw),
            market_energy_mwh=_num(row.market_energy_mwh),
        ).model_dump()
        for row in rows
    ]
    payload = _envelope(
        db,
        grain="daily",
        frequency="daily",
        data=data,
        pagination=Pagination(limit=limit, offset=offset, returned=len(data), total=total),
    )
    payload.update(entitlement_metadata(decision))
    return payload


@router.get("/monthly")
def monthly(
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(120, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    decision = _history_decision(db, request, start_date, end_date)
    stmt = select(CuratedElectricityDemandMonthly)
    if start_date:
        stmt = stmt.where(
            (CuratedElectricityDemandMonthly.year > start_date.year)
            | (
                (CuratedElectricityDemandMonthly.year == start_date.year)
                & (CuratedElectricityDemandMonthly.month >= start_date.month)
            )
        )
    if end_date:
        stmt = stmt.where(
            (CuratedElectricityDemandMonthly.year < end_date.year)
            | (
                (CuratedElectricityDemandMonthly.year == end_date.year)
                & (CuratedElectricityDemandMonthly.month <= end_date.month)
            )
        )
    entitled_year = decision.entitled_history_start.year
    entitled_month = decision.entitled_history_start.month
    stmt = stmt.where(
        (CuratedElectricityDemandMonthly.year > entitled_year)
        | (
            (CuratedElectricityDemandMonthly.year == entitled_year)
            & (CuratedElectricityDemandMonthly.month >= entitled_month)
        )
    )
    rows = db.scalars(
        stmt.order_by(CuratedElectricityDemandMonthly.year, CuratedElectricityDemandMonthly.month)
        .offset(offset)
        .limit(limit)
    ).all()
    data = [
        MonthlyDemandRow(
            year=row.year,
            month=row.month,
            hour_count=row.hour_count,
            ontario_demand_avg_mw=_num(row.ontario_demand_avg_mw),
            ontario_demand_peak_mw=_num(row.ontario_demand_peak_mw),
            ontario_demand_min_mw=_num(row.ontario_demand_min_mw),
            ontario_energy_mwh=_num(row.ontario_energy_mwh),
            ontario_peak_yoy_change_mw=_num(row.ontario_peak_yoy_change_mw) if row.ontario_peak_yoy_change_mw is not None else None,
            ontario_avg_yoy_change_mw=_num(row.ontario_avg_yoy_change_mw) if row.ontario_avg_yoy_change_mw is not None else None,
            ontario_load_factor=_load_factor(
                _num(row.ontario_demand_avg_mw), _num(row.ontario_demand_peak_mw)
            ),
        ).model_dump()
        for row in rows
    ]
    payload = _envelope(
        db,
        grain="monthly",
        frequency="monthly",
        data=data,
        pagination=Pagination(limit=limit, offset=offset, returned=len(data), total=len(data)),
    )
    payload.update(entitlement_metadata(decision))
    return payload


@router.get("/annual")
def annual(request: Request, db: Session = Depends(get_db)) -> dict:
    decision = _history_decision(db, request, None, None)
    rows = db.scalars(
        select(CuratedElectricityDemandAnnual)
        .where(CuratedElectricityDemandAnnual.year >= decision.entitled_history_start.year)
        .order_by(CuratedElectricityDemandAnnual.year)
    ).all()
    data = [
        AnnualDemandRow(
            year=row.year,
            hour_count=row.hour_count,
            ontario_demand_avg_mw=_num(row.ontario_demand_avg_mw),
            ontario_demand_peak_mw=_num(row.ontario_demand_peak_mw),
            ontario_demand_min_mw=_num(row.ontario_demand_min_mw),
            ontario_energy_mwh=_num(row.ontario_energy_mwh),
            ontario_peak_yoy_change_mw=_num(row.ontario_peak_yoy_change_mw) if row.ontario_peak_yoy_change_mw is not None else None,
            ontario_avg_yoy_change_mw=_num(row.ontario_avg_yoy_change_mw) if row.ontario_avg_yoy_change_mw is not None else None,
            ontario_avg_yoy_change_pct=_num(row.ontario_avg_yoy_change_pct) if row.ontario_avg_yoy_change_pct is not None else None,
        ).model_dump()
        for row in rows
    ]
    payload = _envelope(db, grain="annual", frequency="annual", data=data, pagination=None)
    payload.update(entitlement_metadata(decision))
    return payload


@router.get("/hourly/{observation_id}/lineage")
def observation_lineage(observation_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        obs_uuid = uuid.UUID(observation_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Observation not found.") from exc
    row = db.get(CuratedElectricityDemandHourly, obs_uuid)
    if row is None:
        raise HTTPException(status_code=404, detail="Observation not found.")
    ingestion = db.get(SourceIngestion, row.source_ingestion_id)
    dataset = db.get(SourceDataset, row.source_dataset_id)
    publisher = db.get(Publisher, dataset.publisher_id) if dataset else None
    return {
        "observation_id": str(row.observation_id),
        "source_record_reference": row.source_record_reference,
        "lineage": [
            {"step": "publisher", "value": publisher.name if publisher else None},
            {"step": "source_dataset", "value": dataset.name if dataset else None, "url": dataset.source_url if dataset else None},
            {"step": "raw_artifact", "value": ingestion.raw_storage_path if ingestion else None, "content_hash": ingestion.content_hash if ingestion else None},
            {"step": "source_ingestion", "value": str(ingestion.id) if ingestion else None, "status": ingestion.status if ingestion else None},
            {"step": "curated_product", "value": PRODUCT_SLUG, "version": row.data_product_version},
        ],
    }


def _curated_export_rows(
    db: Session, start_date: date | None, end_date: date | None, entitled_start: date
) -> list[CuratedElectricityDemandHourly]:
    stmt = select(CuratedElectricityDemandHourly).where(
        CuratedElectricityDemandHourly.market_date >= entitled_start
    )
    if start_date:
        stmt = stmt.where(CuratedElectricityDemandHourly.market_date >= start_date)
    if end_date:
        stmt = stmt.where(CuratedElectricityDemandHourly.market_date <= end_date)
    return db.scalars(
        stmt.order_by(CuratedElectricityDemandHourly.market_date, CuratedElectricityDemandHourly.hour_ending)
        .limit(200_000)
    ).all()


@router.get("/hourly/download")
def download_hourly(
    request: Request,
    format: str = Query("csv", pattern="^(csv|parquet)$"),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    product, source, retrieved, quality = _product_meta(db)
    decision = _history_decision(db, request, start_date, end_date)
    rows = _curated_export_rows(db, start_date, end_date, decision.entitled_history_start)
    records = [
        {
            "observation_id": str(row.observation_id),
            "market_date": row.market_date.isoformat(),
            "hour_ending": row.hour_ending,
            "interval_start_utc": row.interval_start_utc.isoformat(),
            "interval_end_utc": row.interval_end_utc.isoformat(),
            "timezone": row.timezone,
            "ontario_demand_mw": _num(row.ontario_demand_mw),
            "market_demand_mw": _num(row.market_demand_mw),
            "quality_status": row.quality_status,
            "source_record_reference": row.source_record_reference,
            "data_product_version": row.data_product_version,
        }
        for row in rows
    ]
    if format == "csv":
        buffer = io.StringIO()
        buffer.write(f"# product={product.name}\n")
        buffer.write(f"# product_version={product.version}\n")
        buffer.write(f"# source={source}\n")
        buffer.write(f"# retrieved_at={(retrieved or datetime.now(timezone.utc)).isoformat()}\n")
        buffer.write(f"# quality_status={quality}\n")
        if records:
            writer = csv.DictWriter(buffer, fieldnames=list(records[0].keys()))
            writer.writeheader()
            writer.writerows(records)
        else:
            buffer.write("observation_id,market_date,hour_ending\n")
        payload = io.BytesIO(buffer.getvalue().encode("utf-8"))
        return StreamingResponse(
            payload,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="ontario-electricity-demand-hourly.csv"'},
        )

    table = pa.Table.from_pylist(records) if records else pa.table({"observation_id": pa.array([], type=pa.string())})
    table = table.replace_schema_metadata(
        {
            "product": product.name,
            "product_version": product.version,
            "source": source,
            "quality_status": quality or "",
        }
    )
    buf = io.BytesIO()
    pq.write_table(table, buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.apache.parquet",
        headers={"Content-Disposition": 'attachment; filename="ontario-electricity-demand-hourly.parquet"'},
    )
