"""Commercial product-centric data access. Canonical Ask Bhalo schemas only."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.entitlement import (
    enforce_or_raise,
    entitlement_metadata,
    evaluate_history_window,
    load_entitlement,
    resolve_caller,
)
from data_platform.forecast import error_is_publishable
from data_platform.models.catalog import DataProduct, DataProductMetric, Metric
from data_platform.models.curated import (
    CuratedElectricityDemandAnnual,
    CuratedElectricityDemandDaily,
    CuratedElectricityDemandHourly,
    CuratedElectricityDemandMonthly,
)
from data_platform.models.forecast import (
    CuratedForecastObservation,
    CuratedRealtimeInterval,
    ForecastActualAlignment,
    MetricComparability,
    SourceReportVersion,
)
from data_platform.models.semantic import CuratedAsset

ASSET_ALIASES = {
    "system-demand-hourly": "energy_ontario_system_demand_hourly",
    "day-ahead-forecast": "energy_ontario_demand_forecast_dayahead_hourly",
    "pre-dispatch-forecast": "energy_ontario_demand_forecast_predispatch_hourly",
    "realtime-system-demand": "energy_ontario_system_demand_realtime",
}

FORECAST_SCHEMA = {
    "grain": "forecast report/version × target market hour",
    "fields": [
        {"name": "forecast_id", "type": "uuid"},
        {"name": "forecast_type", "type": "string"},
        {"name": "forecast_issue_timestamp", "type": "timestamptz"},
        {"name": "target_market_date", "type": "date"},
        {"name": "target_hour_ending", "type": "integer"},
        {"name": "target_interval_start", "type": "timestamptz"},
        {"name": "target_interval_end", "type": "timestamptz"},
        {"name": "forecast_horizon_hours", "type": "number"},
        {"name": "forecast_value_mw", "type": "number", "note": "IESO Total Load, not Ontario Demand"},
        {"name": "unit", "type": "string"},
        {"name": "quality_status", "type": "string"},
    ],
}

REALTIME_SCHEMA = {
    "grain": "report version × 5-minute interval",
    "fields": [
        {"name": "observation_id", "type": "uuid"},
        {"name": "market_date", "type": "date"},
        {"name": "hour_ending", "type": "integer"},
        {"name": "interval_number", "type": "integer"},
        {"name": "ontario_demand_mw", "type": "number"},
        {"name": "total_load_mw", "type": "number"},
        {"name": "flag", "type": "string"},
        {"name": "quality_status", "type": "string"},
    ],
}


def _num(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _product(db: Session, slug: str) -> DataProduct:
    product = db.scalar(select(DataProduct).where(DataProduct.slug == slug))
    if product is None:
        raise HTTPException(status_code=404, detail=f"Data product not found: {slug}")
    return product


def _asset_slug(raw: str) -> str:
    return ASSET_ALIASES.get(raw, raw)


def _entitlement(db: Session, request: Request, product: DataProduct, available_start, available_end, start, end):
    identity = resolve_caller(request)
    row = load_entitlement(db, product.slug, identity.plan)
    years = row.history_years if row else None
    decision = evaluate_history_window(
        product_slug=product.slug,
        tier=identity.plan,
        available_start=available_start,
        available_end=available_end,
        requested_start=start,
        requested_end=end,
        history_years=years,
    )
    enforce_or_raise(decision)
    return decision


def _cursor_offset(cursor: str | None, offset: int) -> int:
    if cursor is None or cursor == "":
        return offset
    try:
        value = int(cursor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="cursor must be an integer offset") from exc
    if value < 0:
        raise HTTPException(status_code=400, detail="cursor must be >= 0")
    return value


def _commercial_envelope(product: DataProduct, decision, *, granularity: str, view: str, extra: dict) -> dict:
    return {
        "product": product.name,
        "product_id": product.slug,
        "product_version": product.version,
        "granularity": granularity,
        "view": view,
        "geography": "Ontario",
        **entitlement_metadata(decision),
        **extra,
    }


FORECAST_STAGE = {"DAY_AHEAD": "DAY_AHEAD", "PRE_DISPATCH": "INTRADAY"}

COMMERCIAL_ACTUAL_FIELDS = {
    "hourly": ["market_date", "hour_ending", "interval_start", "interval_end", "ontario_demand_mw", "market_demand_mw", "quality_status"],
    "daily": ["market_date", "average_demand_mw", "peak_demand_mw", "minimum_demand_mw"],
    "monthly": ["year", "month", "average_demand_mw", "peak_demand_mw"],
    "annual": ["year", "average_demand_mw", "peak_demand_mw"],
}


def horizon_bucket(hours: float) -> str:
    if hours >= 24:
        return "24h+"
    if hours >= 12:
        return "12–24h"
    if hours >= 6:
        return "6–12h"
    if hours >= 3:
        return "3–6h"
    if hours >= 1:
        return "1–3h"
    return "<1h"


def register_commercial_routes(router: APIRouter) -> None:
    @router.get("/{slug}/data")
    def get_product_data(
        slug: str,
        request: Request,
        start_date: date | None = None,
        end_date: date | None = None,
        granularity: str = Query("hourly"),
        view: str = Query("actual"),
        metrics: str | None = None,
        limit: int = Query(500, ge=1, le=5000),
        offset: int = Query(0, ge=0),
        cursor: str | None = None,
        db: Session = Depends(get_db),
    ) -> dict:
        product = _product(db, slug)
        grain = granularity.strip().lower()
        view_name = view.strip().lower()
        if grain not in {"hourly", "daily", "monthly", "annual"}:
            raise HTTPException(status_code=400, detail="granularity must be hourly, daily, monthly, or annual")
        if view_name not in {"actual", "forecast"}:
            raise HTTPException(status_code=400, detail="view must be actual or forecast")
        if view_name == "forecast" and grain != "hourly":
            raise HTTPException(status_code=400, detail="forecast view is hourly")
        skip = _cursor_offset(cursor, offset)
        wanted = [item.strip() for item in metrics.split(",")] if metrics else []
        if view_name == "forecast":
            return _product_forecast_data(db, request, product, start_date, end_date, limit, skip)
        return _product_actual_data(db, request, product, grain, start_date, end_date, limit, skip, wanted)

    @router.get("/{slug}/download")
    def download_product(
        slug: str,
        request: Request,
        format: str = Query("csv", pattern="^(csv|parquet)$"),
        start_date: date | None = None,
        end_date: date | None = None,
        granularity: str = Query("hourly"),
        view: str = Query("actual"),
        metrics: str | None = None,
        db: Session = Depends(get_db),
    ):
        payload = get_product_data(
            slug,
            request,
            start_date,
            end_date,
            granularity,
            view,
            metrics,
            5000,
            0,
            None,
            db,
        )
        rows = payload.get("data") or []
        filename = f"{slug.replace('.', '_')}_{view}_{granularity}.{format}"
        if format == "csv":
            buffer = io.StringIO()
            if rows:
                writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            return StreamingResponse(
                iter([buffer.getvalue()]),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        table = pa.Table.from_pylist(rows) if rows else pa.table({})
        sink = io.BytesIO()
        pq.write_table(table, sink)
        return StreamingResponse(
            iter([sink.getvalue()]),
            media_type="application/vnd.apache.parquet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/{slug}/analytics/demand-trends")
    def demand_trends(
        slug: str,
        request: Request,
        start_date: date | None = None,
        end_date: date | None = None,
        db: Session = Depends(get_db),
    ) -> dict:
        product = _product(db, slug)
        coverage = db.execute(
            select(
                func.min(CuratedElectricityDemandDaily.market_date),
                func.max(CuratedElectricityDemandDaily.market_date),
            )
        ).one()
        decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
        stmt = select(CuratedElectricityDemandDaily).where(
            CuratedElectricityDemandDaily.market_date >= decision.entitled_history_start
        )
        if start_date:
            stmt = stmt.where(CuratedElectricityDemandDaily.market_date >= start_date)
        if end_date:
            stmt = stmt.where(CuratedElectricityDemandDaily.market_date <= end_date)
        rows = db.scalars(stmt.order_by(CuratedElectricityDemandDaily.market_date.desc()).limit(366)).all()
        return _commercial_envelope(
            product,
            decision,
            granularity="daily",
            view="actual",
            extra={
                "analytics": "demand-trends",
                "data": [
                    {
                        "market_date": row.market_date.isoformat(),
                        "average_demand_mw": _num(row.ontario_demand_avg_mw),
                        "peak_demand_mw": _num(row.ontario_demand_peak_mw),
                        "minimum_demand_mw": _num(row.ontario_demand_min_mw),
                    }
                    for row in rows
                ],
            },
        )

    @router.get("/{slug}/metrics/{metric_slug}/data")
    def get_product_metric_data(
        slug: str,
        metric_slug: str,
        request: Request,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = Query(500, ge=1, le=5000),
        db: Session = Depends(get_db),
    ) -> dict:
        product = _product(db, slug)
        metric = db.scalar(select(Metric).where(Metric.slug == metric_slug))
        if metric is None or metric.certification_status not in {"validated", "certified"}:
            raise HTTPException(status_code=404, detail="Metric is not available on the commercial product")
        link = db.scalar(
            select(DataProductMetric).where(
                DataProductMetric.data_product_id == product.id,
                DataProductMetric.metric_id == metric.id,
            )
        )
        if link is None or not link.in_current_release:
            raise HTTPException(status_code=404, detail="Metric is not part of this data product")
        grain = (metric.time_grain or metric.frequency or "hourly").lower()
        if "day" in grain:
            grain = "daily"
        elif "month" in grain:
            grain = "monthly"
        elif "year" in grain or "annual" in grain:
            grain = "annual"
        else:
            grain = "hourly"
        payload = _product_actual_data(db, request, product, grain, start_date, end_date, limit, 0, [])
        payload["metric"] = metric.slug
        return payload

    @router.get("/{slug}/provenance")
    def product_provenance(slug: str, db: Session = Depends(get_db)) -> dict:
        product = _product(db, slug)
        return {
            "product": product.name,
            "product_slug": product.slug,
            "product_version": product.version,
            "publishers": ["Independent Electricity System Operator"],
            "transformations": [
                "timestamp normalization (EST year-round hour-ending)",
                "canonical metric mapping",
                "validation",
                "aggregation of certified actuals",
            ],
            "last_refreshed": None,
            "known_source_limitations": [
                "Forecast values are total load and are not certified comparable to Ontario Demand.",
                "Ask Bhalo retains a longer history than some public publisher windows.",
            ],
        }

    @router.get("/{slug}/assets/{asset_slug}")
    def get_asset(slug: str, asset_slug: str, db: Session = Depends(get_db)) -> dict:
        product = _product(db, slug)
        resolved = _asset_slug(asset_slug)
        asset = db.scalar(
            select(CuratedAsset).where(CuratedAsset.data_product_id == product.id, CuratedAsset.slug == resolved)
        )
        if asset is None:
            raise HTTPException(status_code=404, detail=f"Asset not found: {asset_slug}")
        schema = FORECAST_SCHEMA if "forecast" in resolved else REALTIME_SCHEMA if "realtime" in resolved else None
        return {
            "product": product.name,
            "slug": asset.slug,
            "name": asset.name,
            "description": asset.description,
            "grain": asset.grain,
            "measurement_type": asset.measurement_type,
            "lifecycle": asset.lifecycle,
            "in_current_contract": asset.in_current_contract,
            "status": asset.status,
            "schema": schema,
        }

    @router.get("/{slug}/assets/{asset_slug}/data")
    def get_asset_data(
        slug: str,
        asset_slug: str,
        request: Request,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = Query(500, ge=1, le=5000),
        offset: int = Query(0, ge=0),
        db: Session = Depends(get_db),
    ) -> dict:
        product = _product(db, slug)
        resolved = _asset_slug(asset_slug)
        asset = db.scalar(
            select(CuratedAsset).where(CuratedAsset.data_product_id == product.id, CuratedAsset.slug == resolved)
        )
        if asset is None:
            raise HTTPException(status_code=404, detail=f"Asset not found: {asset_slug}")
        if resolved == "energy_ontario_system_demand_hourly":
            return _hourly_data(db, request, product, start_date, end_date, limit, offset)
        if "forecast" in resolved:
            return _forecast_data(db, request, product, resolved, start_date, end_date, limit, offset)
        if "realtime" in resolved:
            return _realtime_data(db, request, product, start_date, end_date, limit, offset)
        raise HTTPException(status_code=404, detail="No commercial data contract for this asset")

    @router.get("/{slug}/assets/{asset_slug}/download")
    def download_asset(
        slug: str,
        asset_slug: str,
        request: Request,
        format: str = Query("csv", pattern="^(csv|parquet)$"),
        start_date: date | None = None,
        end_date: date | None = None,
        db: Session = Depends(get_db),
    ):
        payload = get_asset_data(slug, asset_slug, request, start_date, end_date, 5000, 0, db)
        rows = payload.get("data") or []
        filename = f"{asset_slug}.{format}"
        if format == "csv":
            buffer = io.StringIO()
            if rows:
                writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            return StreamingResponse(
                iter([buffer.getvalue()]),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        table = pa.Table.from_pylist(rows) if rows else pa.table({})
        sink = io.BytesIO()
        pq.write_table(table, sink)
        return StreamingResponse(
            iter([sink.getvalue()]),
            media_type="application/vnd.apache.parquet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/{slug}/metrics/{metric_slug}")
    def get_product_metric(slug: str, metric_slug: str, db: Session = Depends(get_db)) -> dict:
        product = _product(db, slug)
        metric = db.scalar(select(Metric).where(Metric.slug == metric_slug))
        if metric is None:
            raise HTTPException(status_code=404, detail=f"Metric not found: {metric_slug}")
        link = db.scalar(
            select(DataProductMetric).where(
                DataProductMetric.data_product_id == product.id,
                DataProductMetric.metric_id == metric.id,
            )
        )
        if link is None:
            raise HTTPException(status_code=404, detail="Metric is not part of this data product")
        if metric.certification_status not in {"validated", "certified"} or not link.in_current_release:
            raise HTTPException(status_code=404, detail="Metric is not available on the commercial product")
        return {
            "product": product.name,
            "slug": metric.slug,
            "display_name": metric.display_name,
            "certification_status": metric.certification_status,
            "in_current_release": link.in_current_release,
            "known_limitations": metric.known_limitations,
            "formula": metric.formula,
        }

    @router.get("/{slug}/analytics/forecast-performance")
    def forecast_performance(
        slug: str,
        request: Request,
        start_date: date | None = None,
        end_date: date | None = None,
        forecast_type: str | None = None,
        horizon_min: float | None = None,
        horizon_max: float | None = None,
        db: Session = Depends(get_db),
    ) -> dict:
        product = _product(db, slug)
        stmt = select(CuratedForecastObservation)
        if forecast_type:
            stmt = stmt.where(CuratedForecastObservation.forecast_type == forecast_type.upper())
        if start_date:
            stmt = stmt.where(CuratedForecastObservation.target_market_date >= start_date)
        if end_date:
            stmt = stmt.where(CuratedForecastObservation.target_market_date <= end_date)
        if horizon_min is not None:
            stmt = stmt.where(CuratedForecastObservation.forecast_horizon_hours >= horizon_min)
        if horizon_max is not None:
            stmt = stmt.where(CuratedForecastObservation.forecast_horizon_hours <= horizon_max)
        forecasts = db.scalars(stmt.order_by(CuratedForecastObservation.target_market_date.desc()).limit(500)).all()
        available_start = min((row.target_market_date for row in forecasts), default=None)
        available_end = max((row.target_market_date for row in forecasts), default=None)
        decision = _entitlement(db, request, product, available_start, available_end, start_date, end_date)
        alignments = {
            row.forecast_id: row
            for row in db.scalars(
                select(ForecastActualAlignment).where(
                    ForecastActualAlignment.forecast_id.in_([item.forecast_id for item in forecasts] or [None])
                )
            ).all()
        }
        overlay = []
        publishable = []
        for row in forecasts:
            aligned = alignments.get(row.forecast_id)
            item = {
                "forecast_type": row.forecast_type,
                "forecast_issue_timestamp": row.forecast_issue_timestamp.isoformat(),
                "target_market_date": row.target_market_date.isoformat(),
                "target_hour_ending": row.target_hour_ending,
                "forecast_horizon_hours": row.forecast_horizon_hours,
                "horizon_bucket": horizon_bucket(row.forecast_horizon_hours),
                "forecast_value_mw": _num(row.forecast_value),
                "actual_ontario_demand_mw": _num(aligned.actual_value) if aligned else None,
                "comparability_status": aligned.comparability_status if aligned else "UNKNOWN",
                "error_publishable": bool(aligned.error_publishable) if aligned else False,
                "signed_error_mw": _num(aligned.signed_error_mw) if aligned else None,
            }
            overlay.append(item)
            if aligned and aligned.error_publishable and aligned.signed_error_mw is not None:
                publishable.append(float(aligned.signed_error_mw))
        comparability = db.scalars(select(MetricComparability)).all()
        any_publishable = any(error_is_publishable(row) for row in comparability)
        return {
            "product": product.name,
            "product_version": product.version,
            **entitlement_metadata(decision),
            "status": "published" if any_publishable and publishable else "not_published",
            "reason": None
            if any_publishable
            else (
                "Forecast Total Load is not certified comparable to Ontario Demand. "
                "Overlay series are shown for investigation only; MAE/RMSE/bias remain DRAFT."
            ),
            "sign_convention": "forecast - actual; positive = over-forecast",
            "governed_metrics": {
                "mean_error_mw": None if not publishable else sum(publishable) / len(publishable),
                "mae_mw": None if not publishable else sum(abs(v) for v in publishable) / len(publishable),
            },
            "overlay": overlay,
        }


def _filter_metrics(row: dict, wanted: list[str], grain: str) -> dict:
    if not wanted:
        return row
    allowed = set(COMMERCIAL_ACTUAL_FIELDS[grain])
    keep_keys = {"market_date", "hour_ending", "interval_start", "interval_end", "year", "month", "quality_status"}
    mapped = {
        "ontario_demand_mw": "ontario_demand_mw",
        "market_demand_mw": "market_demand_mw",
        "average_demand_mw": "average_demand_mw",
        "peak_demand_mw": "peak_demand_mw",
        "minimum_demand_mw": "minimum_demand_mw",
        "daily_average_demand_mw": "average_demand_mw",
        "daily_peak_demand_mw": "peak_demand_mw",
        "monthly_peak_demand_mw": "peak_demand_mw",
        "annual_peak_demand_mw": "peak_demand_mw",
    }
    selected = {mapped[name] for name in wanted if name in mapped and mapped[name] in allowed}
    return {key: value for key, value in row.items() if key in keep_keys or key in selected}


def _product_actual_data(db, request, product, grain, start_date, end_date, limit, offset, wanted) -> dict:
    if grain == "hourly":
        coverage = db.execute(
            select(
                func.min(CuratedElectricityDemandHourly.market_date),
                func.max(CuratedElectricityDemandHourly.market_date),
            )
        ).one()
        decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
        stmt = select(CuratedElectricityDemandHourly).where(
            CuratedElectricityDemandHourly.market_date >= decision.entitled_history_start
        )
        if start_date:
            stmt = stmt.where(CuratedElectricityDemandHourly.market_date >= start_date)
        if end_date:
            stmt = stmt.where(CuratedElectricityDemandHourly.market_date <= end_date)
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(
            stmt.order_by(
                CuratedElectricityDemandHourly.market_date.desc(),
                CuratedElectricityDemandHourly.hour_ending.desc(),
            )
            .offset(offset)
            .limit(limit)
        ).all()
        data = [
            _filter_metrics(
                {
                    "market_date": row.market_date.isoformat(),
                    "hour_ending": row.hour_ending,
                    "interval_start": row.interval_start_local.isoformat(),
                    "interval_end": row.interval_end_local.isoformat(),
                    "ontario_demand_mw": _num(row.ontario_demand_mw),
                    "market_demand_mw": _num(row.market_demand_mw),
                    "quality_status": row.quality_status,
                },
                wanted,
                grain,
            )
            for row in rows
        ]
    elif grain == "daily":
        coverage = db.execute(
            select(
                func.min(CuratedElectricityDemandDaily.market_date),
                func.max(CuratedElectricityDemandDaily.market_date),
            )
        ).one()
        decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
        stmt = select(CuratedElectricityDemandDaily).where(
            CuratedElectricityDemandDaily.market_date >= decision.entitled_history_start
        )
        if start_date:
            stmt = stmt.where(CuratedElectricityDemandDaily.market_date >= start_date)
        if end_date:
            stmt = stmt.where(CuratedElectricityDemandDaily.market_date <= end_date)
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(stmt.order_by(CuratedElectricityDemandDaily.market_date.desc()).offset(offset).limit(limit)).all()
        data = [
            _filter_metrics(
                {
                    "market_date": row.market_date.isoformat(),
                    "average_demand_mw": _num(row.ontario_demand_avg_mw),
                    "peak_demand_mw": _num(row.ontario_demand_peak_mw),
                    "minimum_demand_mw": _num(row.ontario_demand_min_mw),
                },
                wanted,
                grain,
            )
            for row in rows
        ]
    elif grain == "monthly":
        coverage = db.execute(
            select(func.min(CuratedElectricityDemandHourly.market_date), func.max(CuratedElectricityDemandHourly.market_date))
        ).one()
        decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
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
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(
            stmt.order_by(CuratedElectricityDemandMonthly.year.desc(), CuratedElectricityDemandMonthly.month.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        data = [
            _filter_metrics(
                {
                    "year": row.year,
                    "month": row.month,
                    "average_demand_mw": _num(row.ontario_demand_avg_mw),
                    "peak_demand_mw": _num(row.ontario_demand_peak_mw),
                },
                wanted,
                grain,
            )
            for row in rows
        ]
    else:
        coverage = db.execute(
            select(func.min(CuratedElectricityDemandHourly.market_date), func.max(CuratedElectricityDemandHourly.market_date))
        ).one()
        decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
        stmt = select(CuratedElectricityDemandAnnual).where(
            CuratedElectricityDemandAnnual.year >= decision.entitled_history_start.year
        )
        if start_date:
            stmt = stmt.where(CuratedElectricityDemandAnnual.year >= start_date.year)
        if end_date:
            stmt = stmt.where(CuratedElectricityDemandAnnual.year <= end_date.year)
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(stmt.order_by(CuratedElectricityDemandAnnual.year.desc()).offset(offset).limit(limit)).all()
        data = [
            _filter_metrics(
                {
                    "year": row.year,
                    "average_demand_mw": _num(row.ontario_demand_avg_mw),
                    "peak_demand_mw": _num(row.ontario_demand_peak_mw),
                },
                wanted,
                grain,
            )
            for row in rows
        ]
    return _commercial_envelope(
        product,
        decision,
        granularity=grain,
        view="actual",
        extra={
            "pagination": {"limit": limit, "cursor": str(offset), "returned": len(data), "total": total},
            "data": data,
        },
    )


def _product_forecast_data(db, request, product, start_date, end_date, limit, offset) -> dict:
    coverage = db.execute(
        select(
            func.min(CuratedForecastObservation.target_market_date),
            func.max(CuratedForecastObservation.target_market_date),
        )
    ).one()
    decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
    stmt = select(CuratedForecastObservation).where(
        CuratedForecastObservation.target_market_date >= decision.entitled_history_start
    )
    if start_date:
        stmt = stmt.where(CuratedForecastObservation.target_market_date >= start_date)
    if end_date:
        stmt = stmt.where(CuratedForecastObservation.target_market_date <= end_date)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(
            CuratedForecastObservation.target_market_date.desc(),
            CuratedForecastObservation.target_hour_ending.desc(),
            CuratedForecastObservation.forecast_issue_timestamp.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()
    data = [
        {
            "target_timestamp": row.target_interval_start.isoformat(),
            "forecast_issue_timestamp": row.forecast_issue_timestamp.isoformat(),
            "forecast_horizon_hours": row.forecast_horizon_hours,
            "forecast_stage": FORECAST_STAGE.get(row.forecast_type, row.forecast_type),
            "forecast_value_mw": _num(row.forecast_value),
            "metric": "total_load",
            "geography": "Ontario",
            "quality_status": row.quality_status,
        }
        for row in rows
    ]
    return _commercial_envelope(
        product,
        decision,
        granularity="hourly",
        view="forecast",
        extra={
            "pagination": {"limit": limit, "cursor": str(offset), "returned": len(data), "total": total},
            "note": "Canonical Ask Bhalo forecast representation. Values are total load, not Ontario Demand.",
            "data": data,
        },
    )


def _hourly_data(db, request, product, start_date, end_date, limit, offset) -> dict:
    coverage = db.execute(
        select(
            func.min(CuratedElectricityDemandHourly.market_date),
            func.max(CuratedElectricityDemandHourly.market_date),
        )
    ).one()
    decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
    stmt = select(CuratedElectricityDemandHourly).where(
        CuratedElectricityDemandHourly.market_date >= decision.entitled_history_start
    )
    count_stmt = select(func.count()).select_from(CuratedElectricityDemandHourly).where(
        CuratedElectricityDemandHourly.market_date >= decision.entitled_history_start
    )
    if start_date:
        stmt = stmt.where(CuratedElectricityDemandHourly.market_date >= start_date)
        count_stmt = count_stmt.where(CuratedElectricityDemandHourly.market_date >= start_date)
    if end_date:
        stmt = stmt.where(CuratedElectricityDemandHourly.market_date <= end_date)
        count_stmt = count_stmt.where(CuratedElectricityDemandHourly.market_date <= end_date)
    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(CuratedElectricityDemandHourly.market_date.desc(), CuratedElectricityDemandHourly.hour_ending.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    data = [
        {
            "observation_id": str(row.observation_id),
            "market_date": row.market_date.isoformat(),
            "hour_ending": row.hour_ending,
            "interval_start_local": row.interval_start_local.isoformat(),
            "interval_end_local": row.interval_end_local.isoformat(),
            "ontario_demand_mw": _num(row.ontario_demand_mw),
            "market_demand_mw": _num(row.market_demand_mw),
            "quality_status": row.quality_status,
        }
        for row in rows
    ]
    return {
        "product": product.name,
        "product_slug": product.slug,
        "product_version": product.version,
        "grain": "one Ontario market hour",
        "frequency": "hourly",
        "quality_status": "certified",
        **entitlement_metadata(decision),
        "pagination": {"limit": limit, "offset": offset, "returned": len(data), "total": total},
        "data": data,
    }


def _forecast_data(db, request, product, asset_slug, start_date, end_date, limit, offset) -> dict:
    forecast_type = "DAY_AHEAD" if "dayahead" in asset_slug or "day-ahead" in asset_slug else "PRE_DISPATCH"
    coverage = db.execute(
        select(
            func.min(CuratedForecastObservation.target_market_date),
            func.max(CuratedForecastObservation.target_market_date),
        ).where(CuratedForecastObservation.forecast_type == forecast_type)
    ).one()
    decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
    stmt = select(CuratedForecastObservation).where(CuratedForecastObservation.forecast_type == forecast_type)
    stmt = stmt.where(CuratedForecastObservation.target_market_date >= decision.entitled_history_start)
    if start_date:
        stmt = stmt.where(CuratedForecastObservation.target_market_date >= start_date)
    if end_date:
        stmt = stmt.where(CuratedForecastObservation.target_market_date <= end_date)
    count_stmt = select(func.count()).select_from(CuratedForecastObservation).where(
        CuratedForecastObservation.forecast_type == forecast_type,
        CuratedForecastObservation.target_market_date >= decision.entitled_history_start,
    )
    if start_date:
        count_stmt = count_stmt.where(CuratedForecastObservation.target_market_date >= start_date)
    if end_date:
        count_stmt = count_stmt.where(CuratedForecastObservation.target_market_date <= end_date)
    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(
            CuratedForecastObservation.target_market_date.desc(),
            CuratedForecastObservation.target_hour_ending.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()
    data = [
        {
            "forecast_id": str(row.forecast_id),
            "forecast_type": row.forecast_type,
            "forecast_issue_timestamp": row.forecast_issue_timestamp.isoformat(),
            "target_market_date": row.target_market_date.isoformat(),
            "target_hour_ending": row.target_hour_ending,
            "target_interval_start": row.target_interval_start.isoformat(),
            "target_interval_end": row.target_interval_end.isoformat(),
            "forecast_horizon_hours": row.forecast_horizon_hours,
            "forecast_horizon_minutes": row.forecast_horizon_minutes,
            "forecast_value_mw": _num(row.forecast_value),
            "unit": row.unit,
            "quality_status": row.quality_status,
            "measure": "IESO Total Load",
        }
        for row in rows
    ]
    return {
        "product": product.name,
        "product_slug": product.slug,
        "product_version": product.version,
        "grain": "forecast report/version × target market hour",
        "frequency": "hourly",
        "quality_status": "validated",
        **entitlement_metadata(decision),
        "pagination": {"limit": limit, "offset": offset, "returned": len(data), "total": total},
        "data": data,
        "note": "Values are IESO Total Load, not Ontario Demand.",
    }


def _realtime_data(db, request, product, start_date, end_date, limit, offset) -> dict:
    coverage = db.execute(
        select(func.min(CuratedRealtimeInterval.market_date), func.max(CuratedRealtimeInterval.market_date))
    ).one()
    decision = _entitlement(db, request, product, coverage[0], coverage[1], start_date, end_date)
    stmt = select(CuratedRealtimeInterval).where(
        CuratedRealtimeInterval.market_date >= decision.entitled_history_start
    )
    if start_date:
        stmt = stmt.where(CuratedRealtimeInterval.market_date >= start_date)
    if end_date:
        stmt = stmt.where(CuratedRealtimeInterval.market_date <= end_date)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(
            CuratedRealtimeInterval.market_date.desc(),
            CuratedRealtimeInterval.hour_ending.desc(),
            CuratedRealtimeInterval.interval_number.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()
    data = [
        {
            "observation_id": str(row.observation_id),
            "market_date": row.market_date.isoformat(),
            "hour_ending": row.hour_ending,
            "interval_number": row.interval_number,
            "interval_start_local": row.interval_start_local.isoformat(),
            "interval_end_local": row.interval_end_local.isoformat(),
            "ontario_demand_mw": _num(row.ontario_demand_mw),
            "total_load_mw": _num(row.total_load_mw),
            "total_energy_mw": _num(row.total_energy_mw),
            "flag": row.flag,
            "quality_status": row.quality_status,
        }
        for row in rows
    ]
    return {
        "product": product.name,
        "product_slug": product.slug,
        "product_version": product.version,
        "grain": "report version × 5-minute interval",
        "frequency": "5_minute",
        "quality_status": "validated",
        **entitlement_metadata(decision),
        "pagination": {"limit": limit, "offset": offset, "returned": len(data), "total": total},
        "data": data,
    }
