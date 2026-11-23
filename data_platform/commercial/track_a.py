"""Commercial query + certification for Track A Demand & Adequacy products."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from data_platform.canonical.demand_forecast import actual_for, evaluation_state, revision_improvement
from data_platform.entitlement import enforce_or_raise, evaluate_history_window, load_entitlement, resolve_caller
from data_platform.ingestion.sources.ieso.adequacy_parser import ape_pct, demand_forecast_error_mw
from data_platform.ingestion.sources.ieso.fsa_parser import peak_to_average_ratio, share_pct
from data_platform.models.canonical import ConsumerProduct, SourceFieldMapping
from data_platform.models.forecast import CuratedDemandActualHourly, ProductEntitlement
from data_platform.models.track_a import (
    CuratedDemandForecastHourlyVintage,
    CuratedFsaSmallCustomerHourly,
    CuratedIndustrialLoadSectorMonthly,
    TrackABackfillProgress,
)

TRACK_A_SLUGS = {
    "energy.ontario.average_demand_forecast_performance": 1,
    "energy.ontario.peak_demand_forecast_performance": 2,
    "energy.ontario.demand_forecast_revision_tracker": 3,
    "energy.ontario.adequacy_forecast_vs_realized_demand": 4,
    "energy.ontario.fsa_small_customer_load_intelligence": 5,
    "energy.ontario.industrial_electricity_activity": 6,
}

FORMULA_VERSION = "1.0.0"


def _jsonable(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _row(data: dict) -> dict:
    return {key: _jsonable(value) for key, value in data.items()}


def _entitled(db: Session, request, slug: str, available_start, available_end, start, end):
    caller = resolve_caller(request)
    entitlement = load_entitlement(db, slug, caller.plan)
    years = entitlement.history_years if entitlement else None
    decision = evaluate_history_window(
        product_slug=slug,
        tier=caller.plan,
        available_start=available_start,
        available_end=available_end,
        requested_start=start,
        requested_end=end,
        history_years=years,
    )
    enforce_or_raise(decision)
    return decision


def _coverage(session: Session, model, date_col):
    start = session.scalar(select(func.min(date_col)))
    end = session.scalar(select(func.max(date_col)))
    return start, end


def product_data(db: Session, request, slug: str, params: dict) -> dict:
    code = TRACK_A_SLUGS[slug]
    if code in {1, 2, 3, 4}:
        return _forecast_product(db, request, slug, code, params)
    if code == 5:
        return _fsa_product(db, request, slug, params)
    return _industrial_product(db, request, slug, params)


def _forecast_product(db: Session, request, slug: str, code: int, params: dict) -> dict:
    start = params.get("start_date")
    end = params.get("end_date")
    hour = params.get("delivery_hour")
    vintage = (params.get("vintage_selector") or ("ALL" if code == 3 else "LAST_PRE_DELIVERY")).upper()
    horizon_min = params.get("forecast_horizon_min")
    horizon_max = params.get("forecast_horizon_max")
    eval_filter = params.get("evaluation_state")
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)

    available_start = db.scalar(select(func.min(CuratedDemandForecastHourlyVintage.delivery_date)))
    available_end = db.scalar(select(func.max(CuratedDemandForecastHourlyVintage.delivery_date)))
    decision = _entitled(db, request, slug, available_start, available_end, start, end)

    stmt = select(CuratedDemandForecastHourlyVintage)
    if decision.entitled_history_start:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.delivery_date >= decision.entitled_history_start)
    if decision.entitled_history_end:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.delivery_date <= decision.entitled_history_end)
    if start:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.delivery_date >= start)
    if end:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.delivery_date <= end)
    if hour is not None:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.hour_ending == int(hour))
    if horizon_min is not None:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.forecast_lead_hours >= float(horizon_min))
    if horizon_max is not None:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.forecast_lead_hours <= float(horizon_max))
    if code == 2:
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.forecast_peak_applicability == "AVAILABLE")
    if vintage == "FIRST":
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.is_first_vintage.is_(True))
    elif vintage == "LATEST":
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.is_latest_vintage.is_(True))
    elif vintage == "LAST_PRE_DELIVERY":
        stmt = stmt.where(CuratedDemandForecastHourlyVintage.is_last_pre_delivery.is_(True))
    if eval_filter == "EVALUATED_COMPLETE":
        stmt = stmt.join(
            CuratedDemandActualHourly,
            (CuratedDemandActualHourly.market_date == CuratedDemandForecastHourlyVintage.delivery_date)
            & (CuratedDemandActualHourly.hour_ending == CuratedDemandForecastHourlyVintage.hour_ending)
            & (CuratedDemandActualHourly.publishable.is_(True)),
        )
    stmt = stmt.order_by(
        CuratedDemandForecastHourlyVintage.delivery_date.desc(),
        CuratedDemandForecastHourlyVintage.hour_ending.desc(),
        CuratedDemandForecastHourlyVintage.forecast_created_at.desc(),
    )
    rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
    has_more = len(rows) > limit
    rows = rows[:limit]
    data = []
    abs_errors = []
    for forecast in rows:
        actual = actual_for(db, forecast.delivery_date, forecast.hour_ending)
        state = evaluation_state(forecast, actual)
        if eval_filter and eval_filter != state:
            continue
        actual_avg = float(actual.actual_average_demand_mw) if actual and actual.actual_average_demand_mw is not None else None
        actual_peak = float(actual.actual_peak_demand_mw) if actual and actual.actual_peak_demand_mw is not None else None
        complete = bool(actual and actual.publishable)
        if code == 1:
            forecast_value = float(forecast.forecast_average_demand_mw) if forecast.forecast_average_demand_mw is not None else None
            error = None if (not complete or forecast_value is None or actual_avg is None) else demand_forecast_error_mw(actual_avg, forecast_value)
            abs_err = None if error is None else abs(error)
            if abs_err is not None:
                abs_errors.append(abs_err)
            data.append(
                _row(
                    {
                        "delivery_date": forecast.delivery_date,
                        "delivery_hour": forecast.hour_ending,
                        "forecast_created_at": forecast.forecast_created_at,
                        "forecast_lead_hours": forecast.forecast_lead_hours,
                        "forecast_average_demand_mw": forecast_value,
                        "actual_average_demand_mw": actual_avg if complete else None,
                        "average_forecast_error_mw": error,
                        "average_absolute_error_mw": abs_err,
                        "average_ape_pct": None if error is None or actual_avg is None else ape_pct(actual_avg, error),
                        "evaluation_state": state,
                        "actual_completeness_status": actual.actual_completeness_status if actual else None,
                        "formula_version": FORMULA_VERSION,
                    }
                )
            )
        elif code == 2:
            forecast_value = float(forecast.forecast_peak_demand_mw) if forecast.forecast_peak_demand_mw is not None else None
            error = None if (not complete or forecast_value is None or actual_peak is None) else demand_forecast_error_mw(actual_peak, forecast_value)
            data.append(
                _row(
                    {
                        "delivery_date": forecast.delivery_date,
                        "delivery_hour": forecast.hour_ending,
                        "forecast_created_at": forecast.forecast_created_at,
                        "forecast_lead_hours": forecast.forecast_lead_hours,
                        "forecast_peak_demand_mw": forecast_value,
                        "forecast_peak_applicability": forecast.forecast_peak_applicability,
                        "actual_peak_demand_mw": actual_peak if complete else None,
                        "peak_forecast_error_mw": error,
                        "peak_absolute_error_mw": None if error is None else abs(error),
                        "peak_ape_pct": None if error is None or actual_peak is None else ape_pct(actual_peak, error),
                        "evaluation_state": state,
                        "formula_version": FORMULA_VERSION,
                    }
                )
            )
        elif code == 3:
            current = float(forecast.forecast_average_demand_mw) if forecast.forecast_average_demand_mw is not None else None
            previous = float(forecast.previous_average_forecast_mw) if forecast.previous_average_forecast_mw is not None else None
            first = float(forecast.first_average_forecast_mw) if forecast.first_average_forecast_mw is not None else None
            last_pre = (
                float(forecast.last_pre_delivery_average_forecast_mw)
                if forecast.last_pre_delivery_average_forecast_mw is not None
                else None
            )
            actual_value = actual_avg if complete else None
            data.append(
                _row(
                    {
                        "delivery_date": forecast.delivery_date,
                        "delivery_hour": forecast.hour_ending,
                        "forecast_created_at": forecast.forecast_created_at,
                        "forecast_lead_hours": forecast.forecast_lead_hours,
                        "forecast_value": current,
                        "previous_forecast_value": previous,
                        "revision_mw": None if current is None or previous is None else current - previous,
                        "first_available_forecast": first,
                        "last_pre_delivery_forecast": last_pre,
                        "latest_available_forecast": float(forecast.latest_average_forecast_mw)
                        if forecast.latest_average_forecast_mw is not None
                        else None,
                        "total_revision_mw": None if first is None or last_pre is None else last_pre - first,
                        "actual_value": actual_value,
                        "early_absolute_error_mw": None
                        if first is None or actual_value is None
                        else abs(first - actual_value),
                        "latest_absolute_error_mw": None
                        if last_pre is None or actual_value is None
                        else abs(last_pre - actual_value),
                        "forecast_improvement_mw": revision_improvement(first, last_pre, actual_value),
                        "evaluation_state": state,
                        "formula_version": FORMULA_VERSION,
                    }
                )
            )
        else:
            realized = None
            if complete and actual_avg is not None and forecast.forecast_average_demand_mw is not None:
                realized = actual_avg - float(forecast.forecast_average_demand_mw)
            data.append(
                _row(
                    {
                        "delivery_date": forecast.delivery_date,
                        "delivery_hour": forecast.hour_ending,
                        "forecast_created_at": forecast.forecast_created_at,
                        "forecast_lead_hours": forecast.forecast_lead_hours,
                        "forecast_ontario_demand_mw": forecast.forecast_ontario_demand_mw,
                        "forecast_average_demand_mw": forecast.forecast_average_demand_mw,
                        "actual_average_demand_mw": actual_avg if complete else None,
                        "forecast_total_supply_mw": forecast.forecast_total_supply_mw,
                        "forecast_total_requirement_mw": forecast.forecast_total_requirement_mw,
                        "forecast_capacity_excess_shortfall_mw": forecast.forecast_capacity_excess_shortfall_mw,
                        "forecast_energy_capacity_excess_shortfall_mwh": forecast.forecast_energy_capacity_excess_shortfall_mwh,
                        "realized_demand_deviation_mw": realized,
                        "evaluation_state": state,
                        "formula_version": FORMULA_VERSION,
                    }
                )
            )
    mae = sum(abs_errors) / len(abs_errors) if abs_errors else None
    return {
        "product": slug,
        "granularity": "hourly",
        "vintage_selector": vintage,
        "mae_mw": mae,
        "formula_version": FORMULA_VERSION,
        "access": {"history_limit_years": decision.history_years},
        "pagination": {"limit": limit, "offset": offset, "returned": len(data), "truncated": has_more},
        "coverage": {
            "available_start": _jsonable(available_start),
            "available_end": _jsonable(available_end),
            "product_available_start": _jsonable(available_start),
            "product_available_end": _jsonable(available_end),
        },
        "data": data,
    }


def _fsa_filters(stmt, decision, start, end, geography, customer_type, price_plan):
    if decision.entitled_history_start:
        stmt = stmt.where(CuratedFsaSmallCustomerHourly.consumption_date >= decision.entitled_history_start)
    if decision.entitled_history_end:
        stmt = stmt.where(CuratedFsaSmallCustomerHourly.consumption_date <= decision.entitled_history_end)
    if start:
        stmt = stmt.where(CuratedFsaSmallCustomerHourly.consumption_date >= start)
    if end:
        stmt = stmt.where(CuratedFsaSmallCustomerHourly.consumption_date <= end)
    if geography:
        stmt = stmt.where(CuratedFsaSmallCustomerHourly.geographic_area_code == geography)
    if customer_type:
        stmt = stmt.where(CuratedFsaSmallCustomerHourly.customer_type == customer_type)
    if price_plan:
        stmt = stmt.where(CuratedFsaSmallCustomerHourly.price_plan == price_plan)
    return stmt


def _fsa_hour_totals(db: Session, decision, start, end, customer_type, price_plan) -> dict:
    stmt = select(
        CuratedFsaSmallCustomerHourly.consumption_date,
        CuratedFsaSmallCustomerHourly.hour_ending,
        func.sum(CuratedFsaSmallCustomerHourly.total_consumption_kwh),
    ).where(CuratedFsaSmallCustomerHourly.source_value_status == "OBSERVED")
    stmt = _fsa_filters(stmt, decision, start, end, None, customer_type, price_plan)
    stmt = stmt.group_by(
        CuratedFsaSmallCustomerHourly.consumption_date,
        CuratedFsaSmallCustomerHourly.hour_ending,
    )
    return {(row[0], row[1]): float(row[2]) for row in db.execute(stmt) if row[2] is not None}


def _fsa_product(db: Session, request, slug: str, params: dict) -> dict:
    start = params.get("start_date")
    end = params.get("end_date")
    geography = params.get("geography")
    customer_type = params.get("customer_type")
    price_plan = params.get("price_plan")
    grain = (params.get("grain") or "HOURLY").upper()
    if grain not in {"HOURLY", "DAILY", "MONTHLY"}:
        grain = "HOURLY"
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)
    available_start = db.scalar(select(func.min(CuratedFsaSmallCustomerHourly.consumption_date)))
    available_end = db.scalar(select(func.max(CuratedFsaSmallCustomerHourly.consumption_date)))
    decision = _entitled(db, request, slug, available_start, available_end, start, end)
    hour_totals = _fsa_hour_totals(db, decision, start, end, customer_type, price_plan)
    stmt = select(CuratedFsaSmallCustomerHourly)
    stmt = _fsa_filters(stmt, decision, start, end, geography, customer_type, price_plan)
    stmt = stmt.order_by(
        CuratedFsaSmallCustomerHourly.consumption_date.desc(),
        CuratedFsaSmallCustomerHourly.hour_ending.desc(),
        CuratedFsaSmallCustomerHourly.geographic_area_code,
    )
    if grain == "HOURLY":
        rows = list(db.scalars(stmt.offset(offset).limit(limit)).all())
    else:
        rows = list(db.scalars(stmt).all())
    hourly_payload = []
    ratio_values = []
    for row in rows:
        kwh = float(row.total_consumption_kwh) if row.total_consumption_kwh is not None else None
        if kwh is not None:
            ratio_values.append(kwh)
        hourly_payload.append(
            {
                "consumption_date": row.consumption_date,
                "hour_ending": row.hour_ending,
                "geographic_area_code": row.geographic_area_code,
                "geographic_precision": row.geographic_precision,
                "customer_type": row.customer_type,
                "price_plan": row.price_plan,
                "total_consumption_kwh": kwh,
                "premise_count": row.premise_count,
                "fsa_consumption_mwh": None if kwh is None else kwh / 1000.0,
                "share_of_reported_small_customer_load_pct": share_pct(
                    kwh, hour_totals.get((row.consumption_date, row.hour_ending))
                ),
                "source_value_status": row.source_value_status,
                "source_lag_days": row.source_lag_days,
                "grain": "HOURLY",
            }
        )
    if grain == "HOURLY":
        data = [_row(item) for item in hourly_payload]
    else:
        grouped: dict[tuple, dict] = {}
        for item in hourly_payload:
            if grain == "DAILY":
                key = (
                    item["consumption_date"],
                    item["geographic_area_code"],
                    item["customer_type"],
                    item["price_plan"],
                )
                period = item["consumption_date"]
            else:
                period = f"{item['consumption_date'].year}{item['consumption_date'].month:02d}"
                key = (period, item["geographic_area_code"], item["customer_type"], item["price_plan"])
            bucket = grouped.setdefault(
                key,
                {
                    "period": period,
                    "geographic_area_code": item["geographic_area_code"],
                    "geographic_precision": item["geographic_precision"],
                    "customer_type": item["customer_type"],
                    "price_plan": item["price_plan"],
                    "total_consumption_kwh": 0.0,
                    "observed": False,
                    "premise_count": None,
                    "grain": grain,
                },
            )
            if item["total_consumption_kwh"] is not None:
                bucket["total_consumption_kwh"] += item["total_consumption_kwh"]
                bucket["observed"] = True
            if item["premise_count"] is not None:
                bucket["premise_count"] = max(bucket["premise_count"] or 0, int(item["premise_count"]))
        period_totals: dict = {}
        for bucket in grouped.values():
            period_totals[bucket["period"]] = period_totals.get(bucket["period"], 0.0) + (
                bucket["total_consumption_kwh"] if bucket["observed"] else 0.0
            )
        aggregated = []
        for bucket in grouped.values():
            kwh = bucket["total_consumption_kwh"] if bucket["observed"] else None
            aggregated.append(
                _row(
                    {
                        "consumption_date": bucket["period"] if grain == "DAILY" else None,
                        "year_month": bucket["period"] if grain == "MONTHLY" else None,
                        "geographic_area_code": bucket["geographic_area_code"],
                        "geographic_precision": bucket["geographic_precision"],
                        "customer_type": bucket["customer_type"],
                        "price_plan": bucket["price_plan"],
                        "total_consumption_kwh": kwh,
                        "premise_count": bucket["premise_count"],
                        "fsa_consumption_mwh": None if kwh is None else kwh / 1000.0,
                        "share_of_reported_small_customer_load_pct": share_pct(kwh, period_totals.get(bucket["period"])),
                        "grain": grain,
                    }
                )
            )
        data = aggregated[offset : offset + limit]
    return {
        "product": slug,
        "granularity": grain.lower(),
        "access": {"history_limit_years": decision.history_years},
        "coverage": {
            "available_start": _jsonable(available_start),
            "available_end": _jsonable(available_end),
            "product_available_start": _jsonable(available_start),
            "product_available_end": _jsonable(available_end),
        },
        "fsa_peak_to_average_ratio": peak_to_average_ratio(ratio_values) if geography else None,
        "pagination": {"limit": limit, "offset": offset, "returned": len(data)},
        "data": data,
        "privacy_note": "Missing or suppressed FSA values are not zero. Privacy-aggregated geography is retained as published.",
    }


def _industrial_product(db: Session, request, slug: str, params: dict) -> dict:
    start_month = params.get("start_month")
    end_month = params.get("end_month")
    sector = params.get("sector")
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)
    available_start = db.scalar(select(func.min(CuratedIndustrialLoadSectorMonthly.year_month)))
    available_end = db.scalar(select(func.max(CuratedIndustrialLoadSectorMonthly.year_month)))
    start_date = date(int(available_start[0:4]), int(available_start[4:6]), 1) if available_start else None
    end_date = date(int(available_end[0:4]), int(available_end[4:6]), 1) if available_end else None
    req_start = date(int(str(start_month)[0:4]), int(str(start_month)[4:6]), 1) if start_month else None
    req_end = date(int(str(end_month)[0:4]), int(str(end_month)[4:6]), 1) if end_month else None
    decision = _entitled(db, request, slug, start_date, end_date, req_start, req_end)
    stmt = select(CuratedIndustrialLoadSectorMonthly)
    if decision.entitled_history_start:
        stmt = stmt.where(
            CuratedIndustrialLoadSectorMonthly.year_month
            >= f"{decision.entitled_history_start.year}{decision.entitled_history_start.month:02d}"
        )
    if decision.entitled_history_end:
        stmt = stmt.where(
            CuratedIndustrialLoadSectorMonthly.year_month
            <= f"{decision.entitled_history_end.year}{decision.entitled_history_end.month:02d}"
        )
    if start_month:
        stmt = stmt.where(CuratedIndustrialLoadSectorMonthly.year_month >= str(start_month))
    if end_month:
        stmt = stmt.where(CuratedIndustrialLoadSectorMonthly.year_month <= str(end_month))
    if sector:
        stmt = stmt.where(
            or_(
                CuratedIndustrialLoadSectorMonthly.sector_id == sector,
                CuratedIndustrialLoadSectorMonthly.sector_name == sector,
            )
        )
    stmt = stmt.order_by(
        CuratedIndustrialLoadSectorMonthly.year_month.desc(),
        CuratedIndustrialLoadSectorMonthly.sector_id,
    )
    rows = list(db.scalars(stmt.offset(offset).limit(limit)).all())
    data = [
        _row(
            {
                "year_month": row.year_month,
                "sector_id": row.sector_id,
                "sector_name": row.sector_name,
                "aggregation_role": row.aggregation_role,
                "industrial_sector_load_mwh": row.reported_load_mwh,
                "sector_share_pct": row.sector_share_pct,
                "sector_mom_growth_pct": row.sector_mom_growth_pct,
                "ontario_demand_mwh": row.ontario_demand_mwh,
                "ontario_demand_completeness": row.ontario_demand_completeness,
                "ontario_demand_mom_growth_pct": row.ontario_demand_mom_growth_pct,
                "relative_growth_differential_pct": row.relative_growth_differential_pct,
                "population_scope": row.population_scope,
                "naics_context": row.naics_context,
                "grain": "MONTHLY",
            }
        )
        for row in rows
    ]
    return {
        "product": slug,
        "granularity": "monthly",
        "access": {"history_limit_years": decision.history_years},
        "coverage": {
            "available_start": available_start,
            "available_end": available_end,
            "product_available_start": available_start,
            "product_available_end": available_end,
        },
        "pagination": {"limit": limit, "offset": offset, "returned": len(data)},
        "data": data,
        "semantic_caveat": (
            "Sector classification reflects the general nature of participant business "
            "and does not necessarily describe every activity at a facility or site."
        ),
    }


def certify_track_a_products(session: Session) -> dict[str, str]:
    """Promote each Track A product independently when gates pass. Never fabricate readiness."""
    results = {}
    vintage_count = session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage)) or 0
    complete_actuals = session.scalar(
        select(func.count()).select_from(CuratedDemandActualHourly).where(CuratedDemandActualHourly.publishable.is_(True))
    ) or 0
    overlap = False
    if vintage_count and complete_actuals:
        overlap = session.scalar(
            select(func.count())
            .select_from(CuratedDemandForecastHourlyVintage)
            .join(
                CuratedDemandActualHourly,
                (CuratedDemandActualHourly.market_date == CuratedDemandForecastHourlyVintage.delivery_date)
                & (CuratedDemandActualHourly.hour_ending == CuratedDemandForecastHourlyVintage.hour_ending)
                & (CuratedDemandActualHourly.publishable.is_(True)),
            )
        ) or 0
        overlap = int(overlap) > 0
    fsa_count = session.scalar(select(func.count()).select_from(CuratedFsaSmallCustomerHourly)) or 0
    industrial_count = session.scalar(select(func.count()).select_from(CuratedIndustrialLoadSectorMonthly)) or 0
    mapping_verified = _adequacy_mappings_verified(session)
    for slug, code in TRACK_A_SLUGS.items():
        row = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == slug))
        if row is None:
            results[slug] = "missing"
            continue
        if code in {1, 2, 3, 4}:
            ready = mapping_verified and overlap
            reason = None if ready else "Adequacy/RT overlap or verified mapping incomplete"
        elif code == 5:
            ready = fsa_count > 0
            reason = None if ready else "FSA supporting asset empty"
        else:
            ready = industrial_count > 0
            reason = None if ready else "Industrial monthly asset empty"
        if ready:
            _promote_beta(session, row, code)
            results[slug] = "BETA"
        else:
            if row.lifecycle not in {"BETA", "LIVE"}:
                row.delivery_status = "WAITING_ON_SOURCE" if reason else row.delivery_status
            results[slug] = row.lifecycle if row.lifecycle in {"BETA", "LIVE"} else f"held: {reason}"
    _seed_entitlements(session)
    return results


def _adequacy_mappings_verified(session: Session) -> bool:
    statuses = list(
        session.scalars(
            select(SourceFieldMapping.verification_status).where(
                SourceFieldMapping.source_dataset_identity == "ieso:dir:Adequacy3"
            )
        ).all()
    )
    return bool(statuses) and all(status == "VERIFIED" for status in statuses)


_TRACK_A_LIMITATIONS = {
    1: (
        "Evaluated error metrics require overlapping Adequacy vintages and complete 12-interval RT hours. "
        "Future vintages remain FORECAST_PENDING_ACTUAL with NULL errors. Sign is actual minus forecast. "
        "Zero actual demand yields NULL APE. DA/PD Total Load minus RT Total Load is not Ontario Demand forecast error."
    ),
    2: (
        "Peak Demand is publisher-horizon limited (lead days 0–10). Outside-horizon rows are EXPECTED_PARTIAL, "
        "not missing, and are not published as zero. Incomplete RT hours are retained but not used as peak actuals."
    ),
    3: (
        "Vintages are sequenced by publisher Created-at, not ingestion time. Duplicate artifacts are idempotent. "
        "Positive forecast_improvement_mw means the later pre-delivery forecast moved closer to actual."
    ),
    4: (
        "Capacity Excess/Shortfall is the publisher [P] value. Ask Bhalo QA recomputes are not a competing commercial definition. "
        "Realized demand deviation uses average demand, not Total Load."
    ),
    5: (
        "Population is publisher small-customer FSA consumption (residential + GS <50 kW), not Ontario Demand. "
        "Missing or suppressed values are not zero. Privacy-aggregated geography is retained as published. "
        "Publisher release lag is EXPECTED_SOURCE_LAG."
    ),
    6: (
        "Sector labels reflect the general nature of participant business and do not necessarily describe every activity at a site. "
        "Directly Connected Load is a distinct publisher measure and is never reconstructed as SUM of sectors. "
        "sector_share_pct is computed only over mutually exclusive LEAF_SECTOR rows."
    ),
}

_TRACK_A_METHODOLOGY = {
    1: (
        "Join Adequacy Average Demand [P] to hourly actual average Ontario Demand [D] = AVG of valid five-minute RT intervals "
        "on delivery_date × delivery_hour. Default vintage is last pre-delivery. Error = actual − forecast."
    ),
    2: (
        "Join Adequacy Peak Demand [P] where forecast_peak_applicability = AVAILABLE to hourly actual peak [D] = MAX of valid "
        "five-minute RT intervals. Outside-horizon Peak is excluded from this product."
    ),
    3: (
        "Every Adequacy forecast vintage is retained. Revisions use publisher Created-at order. Improvement is early absolute "
        "error minus latest pre-delivery absolute error when a valid actual exists."
    ),
    4: (
        "Expose Adequacy demand, supply, requirement, and capacity excess/shortfall [P] beside realized average demand [D] "
        "and realized demand deviation. Not a raw Adequacy XML proxy."
    ),
    5: (
        "Hourly FSA ZIP/CSV is stored at source grain (date × hour × geography × customer type × price plan). "
        "kWh is converted to MWh as [D]. Share uses the reported OBSERVED population for the grouping, never inferred zeros."
    ),
    6: (
        "Monthly industrial sector MWh is published as [P]. MoM growth is NULL when the previous month is missing or zero. "
        "Ontario Demand monthly energy is compared only when the demand month is complete."
    ),
}


def _promote_beta(session: Session, row: ConsumerProduct, code: int) -> None:
    row.lifecycle = "BETA"
    row.delivery_status = "READY"
    row.data_available = True
    row.api_available = True
    row.download_available = True
    row.status = "BETA"
    row.missing_sources = None
    row.quality_status = "validated"
    row.known_limitations = _TRACK_A_LIMITATIONS[code]
    if code <= 4:
        start = session.scalar(select(func.min(CuratedDemandForecastHourlyVintage.delivery_date)))
        end = session.scalar(select(func.max(CuratedDemandForecastHourlyVintage.delivery_date)))
        vintages = session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage)) or 0
        row.history = f"Adequacy vintages {start} to {end}; {vintages} vintage hours retained."
        row.freshness = "Adequacy intra-day vintages; RT after hour complete"
        row.existing_coverage = f"{start}/{end}" if start and end else None
    elif code == 5:
        start = session.scalar(select(func.min(CuratedFsaSmallCustomerHourly.consumption_date)))
        end = session.scalar(select(func.max(CuratedFsaSmallCustomerHourly.consumption_date)))
        row.history = f"FSA consumption {start} to {end}. Publisher lag is expected."
        row.freshness = "EXPECTED_SOURCE_LAG"
        row.existing_coverage = f"{start}/{end}" if start and end else None
    else:
        start = session.scalar(select(func.min(CuratedIndustrialLoadSectorMonthly.year_month)))
        end = session.scalar(select(func.max(CuratedIndustrialLoadSectorMonthly.year_month)))
        row.history = f"Industrial sector months {start} to {end}."
        row.freshness = "monthly"
        row.existing_coverage = f"{start}/{end}" if start and end else None


def _seed_entitlements(session: Session) -> None:
    for slug in TRACK_A_SLUGS:
        for tier, years in (("FREE", 1), ("PAID", 5)):
            row = session.scalar(
                select(ProductEntitlement).where(
                    ProductEntitlement.product_slug == slug,
                    ProductEntitlement.tier == tier,
                )
            )
            if row is None:
                session.add(
                    ProductEntitlement(
                        tier=tier,
                        product_slug=slug,
                        history_years=years,
                        api_access=True,
                        download_access=True,
                        analytics_access=True,
                    )
                )


def track_a_admin_snapshot(session: Session) -> dict:
    vintage_count = session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage)) or 0
    versions = session.scalar(
        select(func.count(func.distinct(CuratedDemandForecastHourlyVintage.source_report_version_id)))
    ) or 0
    fsa_count = session.scalar(select(func.count()).select_from(CuratedFsaSmallCustomerHourly)) or 0
    industrial_count = session.scalar(select(func.count()).select_from(CuratedIndustrialLoadSectorMonthly)) or 0
    complete = session.scalar(
        select(func.count()).select_from(CuratedDemandActualHourly).where(
            CuratedDemandActualHourly.actual_completeness_status == "COMPLETE"
        )
    ) or 0
    partial = session.scalar(
        select(func.count()).select_from(CuratedDemandActualHourly).where(
            CuratedDemandActualHourly.actual_completeness_status == "INCOMPLETE"
        )
    ) or 0
    products = []
    for row in session.scalars(
        select(ConsumerProduct).where(ConsumerProduct.product_code.between(1, 6)).order_by(ConsumerProduct.product_code)
    ):
        products.append(
            {
                "product_code": row.product_code,
                "slug": row.product_id,
                "name": row.name,
                "lifecycle": row.lifecycle,
                "delivery_status": row.delivery_status,
                "data_available": row.data_available,
                "api_available": row.api_available,
                "download_available": row.download_available,
                "history": row.history,
                "freshness": row.freshness,
                "quality_status": row.quality_status,
                "source_families": row.source_families,
                "missing_sources": row.missing_sources,
            }
        )
    forecast_start = session.scalar(select(func.min(CuratedDemandForecastHourlyVintage.delivery_date)))
    forecast_end = session.scalar(select(func.max(CuratedDemandForecastHourlyVintage.delivery_date)))
    fsa_start = session.scalar(select(func.min(CuratedFsaSmallCustomerHourly.consumption_date)))
    fsa_end = session.scalar(select(func.max(CuratedFsaSmallCustomerHourly.consumption_date)))
    industrial_start = session.scalar(select(func.min(CuratedIndustrialLoadSectorMonthly.year_month)))
    industrial_end = session.scalar(select(func.max(CuratedIndustrialLoadSectorMonthly.year_month)))
    overlap_hours = session.scalar(
        select(func.count())
        .select_from(CuratedDemandForecastHourlyVintage)
        .join(
            CuratedDemandActualHourly,
            (CuratedDemandActualHourly.market_date == CuratedDemandForecastHourlyVintage.delivery_date)
            & (CuratedDemandActualHourly.hour_ending == CuratedDemandForecastHourlyVintage.hour_ending)
            & (CuratedDemandActualHourly.publishable.is_(True)),
        )
    ) or 0
    backfill = [
        {
            "adapter_key": row.adapter_key,
            "files_discovered": row.files_discovered,
            "files_downloaded": row.files_downloaded,
            "files_known": row.files_known,
            "files_failed": row.files_failed,
            "files_parsed": row.files_parsed,
            "records_parsed": row.records_parsed,
            "records_standardized": row.records_standardized,
            "records_published": row.records_published,
            "earliest_period": row.earliest_period,
            "latest_period": row.latest_period,
            "remaining_periods": row.remaining_periods,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in session.scalars(select(TrackABackfillProgress).order_by(TrackABackfillProgress.adapter_key)).all()
    ]
    return {
        "adequacy_forecast_rows": int(vintage_count),
        "adequacy_versions": int(versions),
        "adequacy_delivery_start": forecast_start.isoformat() if forecast_start else None,
        "adequacy_delivery_end": forecast_end.isoformat() if forecast_end else None,
        "rt_overlap_hours": int(overlap_hours),
        "complete_actual_hours": int(complete),
        "partial_actual_hours": int(partial),
        "fsa_rows": int(fsa_count),
        "fsa_history_start": fsa_start.isoformat() if fsa_start else None,
        "fsa_history_end": fsa_end.isoformat() if fsa_end else None,
        "industrial_rows": int(industrial_count),
        "industrial_history_start": industrial_start,
        "industrial_history_end": industrial_end,
        "backfill": backfill,
        "products": products,
    }
