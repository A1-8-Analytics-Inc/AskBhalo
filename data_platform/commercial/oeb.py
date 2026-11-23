"""Commercial query and independent certification for OEB Wave 1 products 31–37."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from data_platform.entitlement import enforce_or_raise, evaluate_history_window, load_entitlement, resolve_caller
from data_platform.master_data.resolution import MATCHED
from data_platform.models.canonical import ConsumerProduct, SourceFieldMapping
from data_platform.models.forecast import CaptureRun, ProductEntitlement
from data_platform.models.oeb import (
    CuratedOebBenchmark,
    CuratedOebCustomerConnection,
    CuratedOebDemandConsumption,
    CuratedOebDistributorProfile,
    CuratedOebReliability,
    CuratedOebServiceQuality,
    OebBackfillProgress,
    StandardizedOebRrrObservation,
)
from data_platform.models.organization import OrganizationResolution

OEB_SLUGS = {
    "energy.ontario.electricity_distributor_profile": 31,
    "energy.ontario.distributor_customer_connection_intelligence": 32,
    "energy.ontario.distributor_demand_consumption_intelligence": 33,
    "energy.ontario.distributor_reliability_intelligence": 34,
    "energy.ontario.distributor_service_quality_intelligence": 35,
    "energy.ontario.distributor_interruption_cause_intelligence": 36,
    "energy.ontario.distributor_performance_benchmark_data": 37,
}

ZERO_NOTE = (
    "Some OEB-released datasets replace distributor blanks with zero. "
    "A published zero may be a reported zero or a publisher-populated blank (zero_origin = UNKNOWN)."
)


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


def _as_int(value) -> int | None:
    if value in (None, ""):
        return None
    return int(value)


def _year_window(db, request, slug, years, start_year, end_year):
    """Entitlement for annual OEB products is N latest reporting years, not a rolling calendar from today.

    FREE defaults to the latest reporting year. PAID defaults to up to five.
    An omitted start_year is clipped to the entitled window; an explicit request
    earlier than the entitled window is rejected.
    """
    years = [int(year) for year in years if year is not None]
    start_year = _as_int(start_year)
    end_year = _as_int(end_year)
    if not years:
        return None, 0, -1
    earliest = min(years)
    latest = max(years)
    available_start = date(earliest, 1, 1)
    available_end = date(latest, 12, 31)
    caller = resolve_caller(request)
    entitlement = load_entitlement(db, slug, caller.plan)
    history_years = entitlement.history_years if entitlement else 1
    entitled_min_year = max(earliest, latest - int(history_years) + 1)
    explicit = start_year is not None
    min_year = start_year if explicit else entitled_min_year
    max_year = end_year if end_year is not None else latest
    decision = evaluate_history_window(
        product_slug=slug,
        tier=caller.plan,
        available_start=available_start,
        available_end=available_end,
        requested_start=date(min_year, 1, 1),
        requested_end=date(max_year, 12, 31),
        history_years=history_years,
        as_of=available_end,
    )
    if explicit and min_year < entitled_min_year:
        enforce_or_raise(decision)
    if max_year < min_year:
        return decision, 0, -1
    return decision, max(min_year, entitled_min_year), min(max_year, latest)


def product_data(db: Session, request, slug: str, params: dict) -> dict:
    code = OEB_SLUGS[slug]
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)
    if code == 31:
        return _product_31(db, slug, params, limit, offset)
    if code == 32:
        return _product_32(db, request, slug, params, limit, offset)
    if code == 33:
        return _product_33(db, request, slug, params, limit, offset)
    if code == 34:
        return _product_34(db, request, slug, params, limit, offset)
    if code == 35:
        return _product_35(db, request, slug, params, limit, offset)
    if code == 36:
        return _product_36(db, request, slug, params, limit, offset)
    return _product_37(db, request, slug, params, limit, offset)


def _product_31(db, slug, params, limit, offset) -> dict:
    stmt = select(CuratedOebDistributorProfile)
    if params.get("organization") or params.get("historical_name"):
        needle = f"%{params.get('organization') or params.get('historical_name')}%"
        stmt = stmt.where(
            or_(
                CuratedOebDistributorProfile.legal_name.ilike(needle),
                CuratedOebDistributorProfile.display_name.ilike(needle),
                CuratedOebDistributorProfile.historical_names.ilike(needle),
            )
        )
    if params.get("status"):
        stmt = stmt.where(CuratedOebDistributorProfile.current_status == params["status"])
    if params.get("service_area"):
        stmt = stmt.where(CuratedOebDistributorProfile.service_territory.ilike(f"%{params['service_area']}%"))
    if params.get("rate_class"):
        stmt = stmt.where(CuratedOebDistributorProfile.generic_rate_classes.ilike(f"%{params['rate_class']}%"))
    rows = db.scalars(stmt.order_by(CuratedOebDistributorProfile.display_name).offset(offset).limit(limit)).all()
    data = [
        _row(dict(
            organization=row.display_name,
            legal_name=row.legal_name,
            status=row.current_status,
            historical_names=row.historical_names,
            successor=row.successor_name,
            predecessor=row.predecessor_name,
            generic_rate_classes=row.generic_rate_classes,
            service_territory=row.service_territory,
            available_start_year=row.available_start_year,
            available_end_year=row.available_end_year,
            latest_reporting_year=row.latest_reporting_year,
            republication_count=row.republication_count,
        ))
        for row in rows
    ]
    return {"product": "Ontario Electricity Distributor Profile", "product_id": slug, "granularity": "reference", "data": data}


def _product_32(db, request, slug, params, limit, offset) -> dict:
    years = [y for y in db.scalars(select(func.distinct(CuratedOebCustomerConnection.reporting_year))).all() if y]
    _decision, min_year, max_year = _year_window(db, request, slug, years, params.get("start_year"), params.get("end_year"))
    if max_year < min_year:
        return {"product": "Ontario Distributor Customer & Connection Intelligence", "product_id": slug, "granularity": "annual", "data": []}
    stmt = select(CuratedOebCustomerConnection).where(
        CuratedOebCustomerConnection.resolution_status == MATCHED,
        CuratedOebCustomerConnection.reporting_year >= min_year,
        CuratedOebCustomerConnection.reporting_year <= max_year,
    )
    stmt = _org_rate_filters(stmt, CuratedOebCustomerConnection, params)
    rows = db.scalars(stmt.order_by(CuratedOebCustomerConnection.reporting_year.desc(), CuratedOebCustomerConnection.organization_name).offset(offset).limit(limit)).all()
    data = [
        _row(dict(
            organization=row.organization_name,
            historical_name=row.historical_company_name,
            reporting_year=row.reporting_year,
            rate_class=row.rate_class,
            customer_or_connections=row.customer_or_connections,
            total_count=row.total_count,
            customer_growth_pct=row.customer_growth_pct,
            connection_growth_pct=row.connection_growth_pct,
            rate_class_mix_pct=row.rate_class_mix_pct,
            zero_origin="UNKNOWN" if row.zero_semantics else None,
        ))
        for row in rows
    ]
    return {"product": "Ontario Distributor Customer & Connection Intelligence", "product_id": slug, "granularity": "annual", "data": data}


def _product_33(db, request, slug, params, limit, offset) -> dict:
    years = [y for y in db.scalars(select(func.distinct(CuratedOebDemandConsumption.reporting_year))).all() if y]
    _decision, min_year, max_year = _year_window(db, request, slug, years, params.get("start_year"), params.get("end_year"))
    if max_year < min_year:
        return {"product": "Ontario Distributor Demand & Consumption Intelligence", "product_id": slug, "granularity": "annual", "data": []}
    stmt = select(CuratedOebDemandConsumption).where(
        CuratedOebDemandConsumption.resolution_status == MATCHED,
        CuratedOebDemandConsumption.reporting_year >= min_year,
        CuratedOebDemandConsumption.reporting_year <= max_year,
    )
    stmt = _org_rate_filters(stmt, CuratedOebDemandConsumption, params)
    rows = db.scalars(stmt.order_by(CuratedOebDemandConsumption.reporting_year.desc()).offset(offset).limit(limit)).all()
    data = [
        _row(dict(
            organization=row.organization_name,
            reporting_year=row.reporting_year,
            rate_class=row.rate_class,
            consumption_kwh=row.consumption_kwh,
            consumption_mwh=row.consumption_mwh,
            demand_kw=row.demand_kw,
            measure=params.get("measure") or "consumption_and_demand",
            unit_consumption=row.unit_consumption,
            unit_demand=row.unit_demand,
            yoy_consumption_growth_pct=row.yoy_consumption_growth_pct,
            yoy_demand_growth_pct=row.yoy_demand_growth_pct,
            rate_class_consumption_mix_pct=row.rate_class_consumption_mix_pct,
            zero_origin="UNKNOWN" if row.zero_semantics else None,
        ))
        for row in rows
    ]
    return {"product": "Ontario Distributor Demand & Consumption Intelligence", "product_id": slug, "granularity": "annual", "data": data}


def _product_34(db, request, slug, params, limit, offset) -> dict:
    years = [y for y in db.scalars(select(func.distinct(CuratedOebReliability.reporting_year))).all() if y]
    _decision, min_year, max_year = _year_window(db, request, slug, years, params.get("start_year"), params.get("end_year"))
    if max_year < min_year:
        return {"product": "Ontario Distributor Reliability Intelligence", "product_id": slug, "granularity": "annual", "data": []}
    stmt = select(CuratedOebReliability).where(
        CuratedOebReliability.resolution_status == MATCHED,
        CuratedOebReliability.reporting_year >= min_year,
        CuratedOebReliability.reporting_year <= max_year,
    )
    if params.get("organization"):
        stmt = stmt.where(CuratedOebReliability.organization_name.ilike(f"%{params['organization']}%"))
    if params.get("cause"):
        stmt = stmt.where(CuratedOebReliability.cause_of_interruption.ilike(f"%{params['cause']}%"))
    rows = db.scalars(stmt.order_by(CuratedOebReliability.reporting_year.desc()).offset(offset).limit(limit)).all()
    data = [
        _row(dict(
            organization=row.organization_name,
            reporting_year=row.reporting_year,
            cause=row.cause_of_interruption,
            saidi=row.saidi_total,
            saifi=row.saifi_total,
            caidi=row.caidi,
            interruption_count=row.interruption_count,
            yoy_saidi_change=row.yoy_saidi_change,
            yoy_saifi_change=row.yoy_saifi_change,
            yoy_caidi_change=row.yoy_caidi_change,
            cause_share_pct=row.cause_share_pct,
            zero_origin="UNKNOWN" if row.zero_semantics else None,
        ))
        for row in rows
    ]
    return {"product": "Ontario Distributor Reliability Intelligence", "product_id": slug, "granularity": "annual", "data": data}


def _product_35(db, request, slug, params, limit, offset) -> dict:
    years = [y for y in db.scalars(select(func.distinct(CuratedOebServiceQuality.reporting_year))).all() if y]
    _decision, min_year, max_year = _year_window(db, request, slug, years, params.get("start_year"), params.get("end_year"))
    if max_year < min_year:
        return {"product": "Ontario Distributor Service Quality Intelligence", "product_id": slug, "granularity": "annual", "data": []}
    stmt = select(CuratedOebServiceQuality).where(
        CuratedOebServiceQuality.resolution_status == MATCHED,
        CuratedOebServiceQuality.reporting_year >= min_year,
        CuratedOebServiceQuality.reporting_year <= max_year,
    )
    if params.get("organization"):
        stmt = stmt.where(CuratedOebServiceQuality.organization_name.ilike(f"%{params['organization']}%"))
    if params.get("measure"):
        stmt = stmt.where(CuratedOebServiceQuality.measure_key == params["measure"])
    rows = db.scalars(stmt.order_by(CuratedOebServiceQuality.reporting_year.desc()).offset(offset).limit(limit)).all()
    data = [
        _row(dict(
            organization=row.organization_name,
            reporting_year=row.reporting_year,
            measure=row.measure_key,
            value=row.measure_value,
            unit=row.unit,
            yoy_change=row.yoy_change,
        ))
        for row in rows
    ]
    return {"product": "Ontario Distributor Service Quality Intelligence", "product_id": slug, "granularity": "annual", "data": data}


def _product_36(db, request, slug, params, limit, offset) -> dict:
    payload = _product_34(db, request, slug, params, limit, offset)
    payload["product"] = "Ontario Distributor Interruption Cause Intelligence"
    payload["product_id"] = slug
    payload["data"] = [
        row
        for row in payload.get("data") or []
        if row.get("cause") and str(row.get("cause")).strip().casefold() not in {"all", "total", ""}
    ]
    return payload


def _product_37(db, request, slug, params, limit, offset) -> dict:
    years = [y for y in db.scalars(select(func.distinct(CuratedOebBenchmark.reporting_year))).all() if y]
    year = params.get("year")
    _decision, min_year, max_year = _year_window(db, request, slug, years, year or params.get("start_year"), year or params.get("end_year"))
    if max_year < min_year:
        return {"product": "Ontario Distributor Performance Benchmark Data", "product_id": slug, "granularity": "annual", "data": []}
    stmt = select(CuratedOebBenchmark).where(
        CuratedOebBenchmark.reporting_year >= min_year,
        CuratedOebBenchmark.reporting_year <= max_year,
    )
    if params.get("metric"):
        stmt = stmt.where(CuratedOebBenchmark.metric_key == params["metric"])
    if params.get("organization"):
        stmt = stmt.where(CuratedOebBenchmark.organization_name.ilike(f"%{params['organization']}%"))
    rows = db.scalars(stmt.order_by(CuratedOebBenchmark.reporting_year.desc(), CuratedOebBenchmark.rank_highest).offset(offset).limit(limit)).all()
    data = [
        _row(dict(
            organization=row.organization_name,
            reporting_year=row.reporting_year,
            metric=row.metric_key,
            organization_value=row.organization_value,
            peer_median=row.peer_median,
            peer_percentile=row.peer_percentile,
            rank=row.rank_highest,
            yoy_change=row.yoy_change,
            benchmark_n=row.benchmark_n,
            excluded_count=row.excluded_count,
            benchmark_population_definition=row.benchmark_population_definition,
            unit=row.unit,
        ))
        for row in rows
    ]
    return {"product": "Ontario Distributor Performance Benchmark Data", "product_id": slug, "granularity": "annual", "data": data}


def _org_rate_filters(stmt, model, params):
    if params.get("organization"):
        stmt = stmt.where(model.organization_name.ilike(f"%{params['organization']}%"))
    if params.get("rate_class"):
        stmt = stmt.where(model.rate_class.ilike(f"%{params['rate_class']}%"))
    return stmt


def certify_oeb_products(session: Session) -> dict[str, str]:
    results = {}
    profile_n = session.scalar(select(func.count()).select_from(CuratedOebDistributorProfile)) or 0
    cust_n = session.scalar(select(func.count()).select_from(CuratedOebCustomerConnection).where(CuratedOebCustomerConnection.resolution_status == MATCHED)) or 0
    demand_n = session.scalar(select(func.count()).select_from(CuratedOebDemandConsumption).where(CuratedOebDemandConsumption.resolution_status == MATCHED)) or 0
    rel_n = session.scalar(select(func.count()).select_from(CuratedOebReliability).where(CuratedOebReliability.resolution_status == MATCHED)) or 0
    sq_n = session.scalar(select(func.count()).select_from(CuratedOebServiceQuality).where(CuratedOebServiceQuality.resolution_status == MATCHED)) or 0
    bench_n = session.scalar(select(func.count()).select_from(CuratedOebBenchmark)) or 0
    verified = _oeb_mappings_verified(session)
    unmatched = session.scalar(select(func.count()).select_from(OrganizationResolution).where(OrganizationResolution.status != MATCHED, OrganizationResolution.source_publisher == "oeb")) or 0
    for slug, code in OEB_SLUGS.items():
        row = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == slug))
        if row is None:
            results[slug] = "missing"
            continue
        ready = False
        reason = "supporting asset empty"
        if code == 31:
            ready = profile_n > 0
            reason = None if ready else "Distributor profile not materialized"
        elif code == 32:
            ready = cust_n > 0 and verified
            reason = None if ready else "Customer/connection rows or verified mappings incomplete"
        elif code == 33:
            ready = demand_n > 0 and verified
            reason = None if ready else "Demand/consumption rows incomplete"
        elif code == 34:
            ready = rel_n > 0 and verified
            reason = None if ready else "Reliability rows incomplete"
        elif code == 35:
            ready = sq_n > 0 and verified
            reason = None if ready else "Service quality rows incomplete"
        elif code == 36:
            ready = rel_n > 0 and verified
            reason = None if ready else "Interruption-cause rows incomplete"
        elif code == 37:
            ready = bench_n > 0
            reason = None if ready else "Benchmark rows incomplete"
        if ready:
            _promote_beta(session, row, code, unmatched)
            results[slug] = "BETA"
        else:
            if row.lifecycle not in {"BETA", "LIVE"}:
                row.lifecycle = "DATA_BUILDING"
                row.delivery_status = "IN_BUILD"
                row.status = "DATA_BUILDING"
                row.missing_sources = reason
            results[slug] = row.lifecycle if row.lifecycle in {"BETA", "LIVE"} else f"held: {reason}"
    _seed_entitlements(session)
    return results


def _oeb_mappings_verified(session: Session) -> bool:
    from data_platform.ingestion.sources.oeb.rrr_fields import FIELD_MAPS

    required = {(identity, canonical) for identity, fields in FIELD_MAPS.items() for canonical, _unit, _measure in fields.values()}
    rows = session.scalars(
        select(SourceFieldMapping).where(SourceFieldMapping.publisher == "oeb")
    ).all()
    verified = {
        (row.source_dataset_identity, row.canonical_field)
        for row in rows
        if row.verification_status == "VERIFIED"
    }
    return bool(required) and required <= verified


def _promote_beta(session: Session, row: ConsumerProduct, code: int, unmatched: int) -> None:
    row.lifecycle = "BETA"
    row.delivery_status = "READY"
    row.data_available = True
    row.api_available = True
    row.download_available = True
    row.status = "BETA"
    row.missing_sources = None
    row.quality_status = "validated"
    extra = f" Unmatched OEB names remain in the Resolution Queue ({unmatched}) and are excluded from commercial rows." if unmatched else ""
    if code == 31:
        n = session.scalar(select(func.count()).select_from(CuratedOebDistributorProfile)) or 0
        row.history = f"{n} canonical Ontario electricity distributors."
        row.existing_coverage = row.history
    elif code in {32, 33, 34, 35, 36}:
        model = {
            32: CuratedOebCustomerConnection,
            33: CuratedOebDemandConsumption,
            34: CuratedOebReliability,
            35: CuratedOebServiceQuality,
            36: CuratedOebReliability,
        }[code]
        start = session.scalar(select(func.min(model.reporting_year)))
        end = session.scalar(select(func.max(model.reporting_year)))
        row.history = f"Reporting years {start}–{end}.{extra}"
        row.existing_coverage = f"{start}/{end}"
        row.freshness = "Annual OEB RRR publication"
    else:
        start = session.scalar(select(func.min(CuratedOebBenchmark.reporting_year)))
        end = session.scalar(select(func.max(CuratedOebBenchmark.reporting_year)))
        row.history = f"Benchmark years {start}–{end}. Population = ALL ELIGIBLE ONTARIO ELECTRICITY DISTRIBUTORS."
        row.existing_coverage = f"{start}/{end}"


def _seed_entitlements(session: Session) -> None:
    for slug in OEB_SLUGS:
        for tier, years in (("FREE", 1), ("PAID", 5)):
            existing = session.scalar(
                select(ProductEntitlement).where(ProductEntitlement.product_slug == slug, ProductEntitlement.tier == tier)
            )
            if existing is None:
                session.add(ProductEntitlement(product_slug=slug, tier=tier, history_years=years))
            else:
                existing.history_years = years


def oeb_admin_snapshot(session: Session) -> dict:
    products = []
    for slug, code in OEB_SLUGS.items():
        row = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == slug))
        if row is None:
            continue
        products.append({
            "product_code": code,
            "slug": slug,
            "name": row.name,
            "lifecycle": row.lifecycle,
            "delivery_status": row.delivery_status,
            "data_available": row.data_available,
            "api_available": row.api_available,
            "download_available": row.download_available,
            "quality": row.quality_status,
            "history": row.history,
            "source_dependencies": row.source_families,
            "formula_certification": row.quality_status,
            "commercial_readiness": "READY" if row.data_available and row.api_available else row.lifecycle,
            "missing_sources": row.missing_sources,
        })
    matched = session.scalar(select(func.count()).select_from(OrganizationResolution).where(OrganizationResolution.source_publisher == "oeb", OrganizationResolution.status == MATCHED)) or 0
    unmatched = session.scalar(select(func.count()).select_from(OrganizationResolution).where(OrganizationResolution.source_publisher == "oeb", OrganizationResolution.status != MATCHED)) or 0
    ambiguous = session.scalar(select(func.count()).select_from(OrganizationResolution).where(OrganizationResolution.source_publisher == "oeb", OrganizationResolution.status == "AMBIGUOUS")) or 0
    rejected = session.scalar(select(func.count()).select_from(OrganizationResolution).where(OrganizationResolution.source_publisher == "oeb", OrganizationResolution.status == "REJECTED")) or 0
    resolution_total = matched + unmatched
    std = session.scalar(select(func.count()).select_from(StandardizedOebRrrObservation)) or 0
    zeros = session.scalar(select(func.count()).select_from(StandardizedOebRrrObservation).where(StandardizedOebRrrObservation.zero_semantics.is_not(None))) or 0
    years = [y for y in session.scalars(select(func.distinct(StandardizedOebRrrObservation.reporting_year))).all() if y]
    mappings = list(session.scalars(select(SourceFieldMapping).where(SourceFieldMapping.publisher == "oeb")).all())
    backfill = [
        {"adapter_key": row.adapter_key, "files_discovered": row.files_discovered, "files_completed": row.files_completed, "status": row.status}
        for row in session.scalars(select(OebBackfillProgress)).all()
    ]
    return {
        "products": products,
        "standardized_rows": std,
        "profile_rows": session.scalar(select(func.count()).select_from(CuratedOebDistributorProfile)) or 0,
        "customer_rows": session.scalar(select(func.count()).select_from(CuratedOebCustomerConnection)) or 0,
        "demand_rows": session.scalar(select(func.count()).select_from(CuratedOebDemandConsumption)) or 0,
        "reliability_rows": session.scalar(select(func.count()).select_from(CuratedOebReliability)) or 0,
        "service_quality_rows": session.scalar(select(func.count()).select_from(CuratedOebServiceQuality)) or 0,
        "benchmark_rows": session.scalar(select(func.count()).select_from(CuratedOebBenchmark)) or 0,
        "matched_resolutions": matched,
        "unmatched_resolutions": unmatched,
        "ambiguous_resolutions": ambiguous,
        "rejected_resolutions": rejected,
        "organization_match_pct": round(matched / resolution_total * 100.0, 1) if resolution_total else None,
        "blank_to_zero_values": zeros,
        "zero_semantics": "UNKNOWN_ZERO_ORIGIN",
        "publisher_transformation": "BLANK_TO_ZERO",
        "reporting_years": years,
        "verified_mappings": sum(1 for row in mappings if row.verification_status == "VERIFIED"),
        "mapping_count": len(mappings),
        "rate_classes": 9,
        "benchmark_population_definition": "ALL ELIGIBLE ONTARIO ELECTRICITY DISTRIBUTORS",
        "backfill": backfill,
        "capture_runs": [
            {"adapter_key": row.adapter_key, "status": row.status, "lifecycle": (row.extra or {}).get("lifecycle"), "interruption_reason": (row.extra or {}).get("interruption_reason")}
            for row in session.scalars(select(CaptureRun).where(CaptureRun.adapter_key.like("oeb-%")).order_by(CaptureRun.attempted_at.desc()).limit(20)).all()
        ],
    }
