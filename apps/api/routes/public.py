"""Public commercial product API. Catalogue visibility is not data availability."""

from __future__ import annotations

import csv
import io
from datetime import date

import pyarrow as pa
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from apps.api.routes.commercial import _cursor_offset, _product, _product_actual_data
from data_platform.commercial.catalogue import (
    GRANULARITIES,
    catalogue_summary,
    list_commercial_products,
    public_detail,
    public_list_item,
    require_commercial_product,
    unavailable_error,
)
from data_platform.commercial.track_a import TRACK_A_SLUGS, product_data
from data_platform.commercial.track_b1 import TRACK_B1_SLUGS
from data_platform.commercial.track_b1 import product_data as track_b1_product_data
from data_platform.commercial.oeb import OEB_SLUGS
from data_platform.commercial.oeb import product_data as oeb_product_data

router = APIRouter(prefix="/api/v1/products", tags=["products"])

PUBLIC_FIELDS = {
    "hourly": ("timestamp", "ontario_demand_mw", "market_demand_mw", "quality_status"),
    "daily": ("date", "average_demand_mw", "peak_demand_mw", "minimum_demand_mw"),
    "monthly": ("year", "month", "average_demand_mw", "peak_demand_mw"),
    "annual": ("year", "average_demand_mw", "peak_demand_mw"),
}

FIELD_ALIASES = {
    "date": "market_date",
    "timestamp": "interval_start",
}


def _to_public_row(grain: str, row: dict) -> dict:
    if grain == "hourly":
        mapped = {
            "timestamp": row.get("interval_start"),
            "ontario_demand_mw": row.get("ontario_demand_mw"),
            "market_demand_mw": row.get("market_demand_mw"),
            "quality_status": row.get("quality_status"),
        }
    elif grain == "daily":
        mapped = {
            "date": row.get("market_date"),
            "average_demand_mw": row.get("average_demand_mw"),
            "peak_demand_mw": row.get("peak_demand_mw"),
            "minimum_demand_mw": row.get("minimum_demand_mw"),
        }
    elif grain == "monthly":
        mapped = {
            "year": row.get("year"),
            "month": row.get("month"),
            "average_demand_mw": row.get("average_demand_mw"),
            "peak_demand_mw": row.get("peak_demand_mw"),
        }
    else:
        mapped = {
            "year": row.get("year"),
            "average_demand_mw": row.get("average_demand_mw"),
            "peak_demand_mw": row.get("peak_demand_mw"),
        }
    return {key: mapped[key] for key in PUBLIC_FIELDS[grain] if key in mapped}


def _wanted_internal(fields: str | None, grain: str) -> list[str]:
    from fastapi import HTTPException

    if not fields:
        return []
    allowed = set(PUBLIC_FIELDS[grain])
    wanted = []
    for raw in fields.split(","):
        name = raw.strip()
        if not name:
            continue
        if name not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown field '{name}' for {grain} granularity.",
            )
        wanted.append(FIELD_ALIASES.get(name, name))
    return wanted


def _select_public_fields(row: dict, fields: str | None, grain: str) -> dict:
    if not fields:
        return row
    allowed = {item.strip() for item in fields.split(",") if item.strip()}
    return {key: value for key, value in row.items() if key in allowed}


def _released_data(
    db: Session,
    request: Request,
    slug: str,
    *,
    start_date: date | None,
    end_date: date | None,
    granularity: str,
    fields: str | None,
    limit: int,
    offset: int,
    cursor: str | None,
) -> dict:
    from fastapi import HTTPException

    product = _product(db, slug)
    grain = granularity.strip().lower()
    if grain not in GRANULARITIES:
        raise HTTPException(status_code=400, detail="granularity must be hourly, daily, monthly, or annual")
    skip = _cursor_offset(cursor, offset)
    payload = _product_actual_data(
        db,
        request,
        product,
        grain,
        start_date,
        end_date,
        limit,
        skip,
        _wanted_internal(fields, grain),
    )
    data = [_select_public_fields(_to_public_row(grain, row), fields, grain) for row in payload.get("data") or []]
    return {
        "product": product.name,
        "product_id": product.slug,
        "product_version": product.version,
        "granularity": grain,
        "geography": "Ontario",
        "access": {"history_limit_years": payload.get("access", {}).get("history_limit_years")},
        "pagination": payload.get("pagination"),
        "data": data,
    }


@router.get("")
def list_products(db: Session = Depends(get_db)) -> dict:
    items = list_commercial_products(db)
    return {"data": [public_list_item(item) for item in items], "summary": catalogue_summary(items)}


@router.get("/{slug}")
def get_product(slug: str, db: Session = Depends(get_db)) -> dict:
    items = list_commercial_products(db)
    item = require_commercial_product(db, slug)
    return public_detail(item, items)


@router.get("/{slug}/data")
def get_product_data(
    slug: str,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
    granularity: str = Query("hourly"),
    fields: str | None = None,
    limit: int = Query(500, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    cursor: str | None = None,
    delivery_hour: int | None = None,
    vintage_selector: str | None = None,
    forecast_horizon_min: float | None = None,
    forecast_horizon_max: float | None = None,
    evaluation_state: str | None = None,
    geography: str | None = None,
    customer_type: str | None = None,
    price_plan: str | None = None,
    grain: str | None = None,
    start_month: str | None = None,
    end_month: str | None = None,
    sector: str | None = None,
    interface: str | None = None,
    outage_horizon: str | None = None,
    publication_as_of: str | None = None,
    view: str | None = None,
    intertie: str | None = None,
    direction: str | None = None,
    auction_type: str | None = None,
    auction_round: str | None = None,
    auction_period: str | None = None,
    path: str | None = None,
    status: str | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    organization: str | None = None,
    rate_class: str | None = None,
    measure: str | None = None,
    metric: str | None = None,
    cause: str | None = None,
    year: int | None = None,
    historical_name: str | None = None,
    service_area: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    item = require_commercial_product(db, slug)
    if not item.api_available:
        raise unavailable_error(item, "data API")
    if slug in TRACK_A_SLUGS:
        return product_data(
            db,
            request,
            slug,
            {
                "start_date": start_date,
                "end_date": end_date,
                "limit": limit,
                "offset": _cursor_offset(cursor, offset),
                "delivery_hour": delivery_hour,
                "vintage_selector": vintage_selector,
                "forecast_horizon_min": forecast_horizon_min,
                "forecast_horizon_max": forecast_horizon_max,
                "evaluation_state": evaluation_state,
                "geography": geography,
                "customer_type": customer_type,
                "price_plan": price_plan,
                "grain": grain or granularity,
                "start_month": start_month,
                "end_month": end_month,
                "sector": sector,
            },
        )
    if slug in TRACK_B1_SLUGS:
        return track_b1_product_data(
            db,
            request,
            slug,
            {
                "start_date": start_date,
                "end_date": end_date,
                "limit": limit,
                "offset": _cursor_offset(cursor, offset),
                "grain": grain or granularity,
                "interface": interface,
                "outage_horizon": outage_horizon,
                "publication_as_of": publication_as_of,
                "view": view,
                "intertie": intertie,
                "direction": direction,
                "auction_type": auction_type,
                "auction_round": auction_round,
                "auction_period": auction_period,
                "path": path,
                "status": status,
                "start_month": start_month,
                "end_month": end_month,
            },
        )
    if slug in OEB_SLUGS:
        return oeb_product_data(
            db,
            request,
            slug,
            {
                "limit": limit,
                "offset": _cursor_offset(cursor, offset),
                "start_year": start_year,
                "end_year": end_year,
                "organization": organization,
                "rate_class": rate_class,
                "measure": measure,
                "metric": metric,
                "cause": cause,
                "year": year,
                "historical_name": historical_name,
                "service_area": service_area,
                "status": status,
            },
        )
    return _released_data(
        db,
        request,
        slug,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
        fields=fields,
        limit=limit,
        offset=offset,
        cursor=cursor,
    )


@router.get("/{slug}/download")
def download_product(
    slug: str,
    request: Request,
    format: str = Query("csv", pattern="^(csv|parquet)$"),
    start_date: date | None = None,
    end_date: date | None = None,
    granularity: str = Query("hourly"),
    fields: str | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    organization: str | None = None,
    rate_class: str | None = None,
    measure: str | None = None,
    metric: str | None = None,
    cause: str | None = None,
    year: int | None = None,
    db: Session = Depends(get_db),
):
    item = require_commercial_product(db, slug)
    if not item.download_available:
        raise unavailable_error(item, "download")
    if slug in TRACK_A_SLUGS:
        payload = product_data(
            db,
            request,
            slug,
            {"start_date": start_date, "end_date": end_date, "limit": 5000, "offset": 0, "grain": granularity},
        )
    elif slug in TRACK_B1_SLUGS:
        payload = track_b1_product_data(
            db,
            request,
            slug,
            {"start_date": start_date, "end_date": end_date, "limit": 5000, "offset": 0, "grain": granularity, "view": "LATEST"},
        )
    elif slug in OEB_SLUGS:
        payload = oeb_product_data(
            db,
            request,
            slug,
            {
                "limit": 5000,
                "offset": 0,
                "start_year": start_year,
                "end_year": end_year,
                "organization": organization,
                "rate_class": rate_class,
                "measure": measure,
                "metric": metric,
                "cause": cause,
                "year": year,
            },
        )
    else:
        payload = _released_data(
            db,
            request,
            slug,
            start_date=start_date,
            end_date=end_date,
            granularity=granularity,
            fields=fields,
            limit=5000,
            offset=0,
            cursor=None,
        )
    rows = payload.get("data") or []
    filename = f"{slug.replace('.', '_')}_{granularity}.{format}"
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
