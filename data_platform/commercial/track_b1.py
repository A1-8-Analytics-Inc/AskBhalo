"""Commercial query + independent certification for Track B1 products 27–30."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from data_platform.entitlement import enforce_or_raise, evaluate_history_window, load_entitlement, resolve_caller
from data_platform.ingestion.sources.ieso.intertie_schedule_flow_parser import (
    directional_limit_utilization_pct,
    schedule_flow_deviation_mw,
)
from data_platform.ingestion.sources.ieso.tra_parser import auction_mcp_change, rights_ttc_ratio_pct, st_lt_mcp_spread
from data_platform.models.canonical import ConsumerProduct, IntertieSignConvention, SourceFieldMapping
from data_platform.models.forecast import CaptureRun, ProductEntitlement
from data_platform.models.track_b1 import (
    CuratedTransmissionOutageCapacityImpact,
    CuratedTransmissionTariffPeakHourly,
    StandardizedIesoDaIntertieLmp,
    StandardizedIesoIntertieFlow5min,
    StandardizedIesoIntertieLimit,
    StandardizedIesoIntertieScheduleHourly,
    StandardizedIesoTraAuctionResult,
    StandardizedIesoTraTtc,
    StandardizedIesoTxLimitInterface,
    TrackB1BackfillProgress,
)

TRACK_B1_SLUGS = {
    "energy.ontario.intertie_schedule_flow_limit_utilization": 27,
    "energy.ontario.transmission_outage_capacity_impact": 28,
    "energy.ontario.transmission_rights_auction_and_congestion_value": 29,
    "energy.ontario.transmission_peak_and_network_charge_intelligence": 30,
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


def direction_verified(session: Session) -> bool:
    row = session.scalar(select(IntertieSignConvention).limit(1))
    return bool(row and row.verification_status == "VERIFIED")


def product_data(db: Session, request, slug: str, params: dict) -> dict:
    code = TRACK_B1_SLUGS[slug]
    if code == 27:
        return _product_27(db, request, slug, params)
    if code == 28:
        return _product_28(db, request, slug, params)
    if code == 29:
        return _product_29(db, request, slug, params)
    return _product_30(db, request, slug, params)


def _product_27(db: Session, request, slug: str, params: dict) -> dict:
    start = params.get("start_date")
    end = params.get("end_date")
    intertie = params.get("intertie")
    grain = (params.get("grain") or "HOURLY").upper()
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)
    verified = direction_verified(db)
    available_start = db.scalar(select(func.min(StandardizedIesoIntertieScheduleHourly.market_date)))
    available_end = db.scalar(select(func.max(StandardizedIesoIntertieScheduleHourly.market_date)))
    decision = _entitled(db, request, slug, available_start, available_end, start, end)
    if grain == "5_MINUTE":
        stmt = select(StandardizedIesoIntertieFlow5min)
        if decision.entitled_history_start:
            stmt = stmt.where(StandardizedIesoIntertieFlow5min.market_date >= decision.entitled_history_start)
        if decision.entitled_history_end:
            stmt = stmt.where(StandardizedIesoIntertieFlow5min.market_date <= decision.entitled_history_end)
        if start:
            stmt = stmt.where(StandardizedIesoIntertieFlow5min.market_date >= start)
        if end:
            stmt = stmt.where(StandardizedIesoIntertieFlow5min.market_date <= end)
        if intertie:
            stmt = stmt.where(StandardizedIesoIntertieFlow5min.intertie_zone_name == intertie)
        stmt = stmt.order_by(
            StandardizedIesoIntertieFlow5min.market_date.desc(),
            StandardizedIesoIntertieFlow5min.hour_ending.desc(),
            StandardizedIesoIntertieFlow5min.interval_number.desc(),
        )
        rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
        has_more = len(rows) > limit
        rows = rows[:limit]
        data = [
            _row(
                dict(
                    market_date=row.market_date,
                    hour_ending=row.hour_ending,
                    interval_number=row.interval_number,
                    intertie=row.intertie_zone_name,
                    actual_flow_mw=row.actual_flow_mw,
                    grain="5_MINUTE",
                    direction_contract="VERIFIED" if verified else "UNVERIFIED",
                    directional_limit_utilization_pct=None,
                )
            )
            for row in rows
        ]
        return {
            "product": "Intertie Schedule, Flow & Limit Utilization",
            "product_id": slug,
            "grain": "5_MINUTE",
            "direction_contract": "VERIFIED" if verified else "UNVERIFIED",
            "coverage": {"available_start": _jsonable(available_start), "available_end": _jsonable(available_end)},
            "pagination": {"limit": limit, "offset": offset, "has_more": has_more},
            "data": data,
        }
    stmt = select(StandardizedIesoIntertieScheduleHourly)
    if decision.entitled_history_start:
        stmt = stmt.where(StandardizedIesoIntertieScheduleHourly.market_date >= decision.entitled_history_start)
    if decision.entitled_history_end:
        stmt = stmt.where(StandardizedIesoIntertieScheduleHourly.market_date <= decision.entitled_history_end)
    if start:
        stmt = stmt.where(StandardizedIesoIntertieScheduleHourly.market_date >= start)
    if end:
        stmt = stmt.where(StandardizedIesoIntertieScheduleHourly.market_date <= end)
    if intertie:
        stmt = stmt.where(StandardizedIesoIntertieScheduleHourly.intertie_zone_name == intertie)
    stmt = stmt.order_by(
        StandardizedIesoIntertieScheduleHourly.market_date.desc(),
        StandardizedIesoIntertieScheduleHourly.hour_ending.desc(),
    )
    rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
    has_more = len(rows) > limit
    rows = rows[:limit]
    data = []
    for row in rows:
        net = row.net_schedule_mw if row.net_schedule_mw is not None else row.recomputed_net_schedule_mw
        data.append(
            _row(
                dict(
                    market_date=row.market_date,
                    hour_ending=row.hour_ending,
                    intertie=row.intertie_zone_name,
                    scheduled_import_mw=row.scheduled_import_mw,
                    scheduled_export_mw=row.scheduled_export_mw,
                    net_schedule_mw=net,
                    recomputed_net_schedule_mw=row.recomputed_net_schedule_mw,
                    actual_flow_mw=None,
                    applicable_directional_limit_mw=None,
                    schedule_flow_deviation_mw=None,
                    directional_limit_utilization_pct=None,
                    grain="HOURLY",
                    direction_contract="VERIFIED" if verified else "UNVERIFIED",
                )
            )
        )
    return {
        "product": "Intertie Schedule, Flow & Limit Utilization",
        "product_id": slug,
        "grain": "HOURLY",
        "direction_contract": "VERIFIED" if verified else "UNVERIFIED",
        "coverage": {"available_start": _jsonable(available_start), "available_end": _jsonable(available_end)},
        "pagination": {"limit": limit, "offset": offset, "has_more": has_more},
        "data": data,
        "known_limitations": (
            "Utilization is blocked until publisher sign/direction semantics are VERIFIED. "
            "Import and export schedules are preserved as published. Flow remains a signed source field."
        ),
    }


def _product_28(db: Session, request, slug: str, params: dict) -> dict:
    start = params.get("start_date")
    end = params.get("end_date")
    interface = params.get("interface")
    horizon = params.get("outage_horizon")
    view = (params.get("view") or "LATEST").upper()
    as_of = params.get("publication_as_of")
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)
    available_start = db.scalar(select(func.min(CuratedTransmissionOutageCapacityImpact.publication_timestamp)))
    available_end = db.scalar(select(func.max(CuratedTransmissionOutageCapacityImpact.publication_timestamp)))
    start_d = start
    end_d = end
    if isinstance(available_start, datetime):
        avail_start_d = available_start.date()
        avail_end_d = available_end.date() if available_end else None
    else:
        avail_start_d, avail_end_d = available_start, available_end
    decision = _entitled(db, request, slug, avail_start_d, avail_end_d, start_d, end_d)
    stmt = select(CuratedTransmissionOutageCapacityImpact)
    if view == "LATEST":
        stmt = stmt.where(CuratedTransmissionOutageCapacityImpact.is_latest_vintage.is_(True))
    if view == "AS_OF" and as_of:
        as_of_dt = datetime.fromisoformat(str(as_of).replace("Z", "+00:00"))
        stmt = stmt.where(CuratedTransmissionOutageCapacityImpact.publication_timestamp <= as_of_dt)
    if interface:
        stmt = stmt.where(CuratedTransmissionOutageCapacityImpact.interface_name == interface)
    if horizon:
        stmt = stmt.where(CuratedTransmissionOutageCapacityImpact.outage_horizon == horizon.upper())
    if start:
        stmt = stmt.where(CuratedTransmissionOutageCapacityImpact.start_date >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc))
    if end:
        stmt = stmt.where(CuratedTransmissionOutageCapacityImpact.start_date <= datetime.combine(end, datetime.max.time(), tzinfo=timezone.utc))
    stmt = stmt.order_by(
        CuratedTransmissionOutageCapacityImpact.publication_timestamp.desc(),
        CuratedTransmissionOutageCapacityImpact.interface_name.asc(),
    )
    rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
    has_more = len(rows) > limit
    rows = rows[:limit]
    data = [
        _row(
            dict(
                interface=row.interface_name,
                interface_code=row.interface_code,
                outage_horizon=row.outage_horizon,
                publication_timestamp=row.publication_timestamp,
                start_date=row.start_date,
                end_date=row.end_date,
                all_in_service_limit_mw=row.all_in_service_limit_mw,
                outage_limit_mw=row.outage_limit_mw,
                capacity_reduction_mw=row.capacity_reduction_mw,
                capacity_reduction_pct=row.capacity_reduction_pct,
                remaining_capability_pct=row.remaining_capability_pct,
                prior_published_outage_limit_mw=row.prior_published_outage_limit_mw,
                limit_revision_mw=row.limit_revision_mw,
                first_published_outage_limit_mw=row.first_published_outage_limit_mw,
                latest_published_outage_limit_mw=row.latest_published_outage_limit_mw,
                publication_lead_days=row.publication_lead_days,
                vintage_sequence=row.vintage_sequence,
                is_latest_vintage=row.is_latest_vintage,
                quality_flag=row.quality_flag,
                identity_match_status=row.identity_match_status,
            )
        )
        for row in rows
    ]
    return {
        "product": "Transmission Outage Capacity Impact",
        "product_id": slug,
        "view": view,
        "coverage": {"available_start": _jsonable(available_start), "available_end": _jsonable(available_end)},
        "pagination": {"limit": limit, "offset": offset, "has_more": has_more},
        "data": data,
    }


def _product_29(db: Session, request, slug: str, params: dict) -> dict:
    view = (params.get("view") or "AUCTION_RESULTS").upper()
    auction_type = params.get("auction_type")
    auction_round = params.get("auction_round")
    path = params.get("path")
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)
    available_start = db.scalar(select(func.min(StandardizedIesoTraAuctionResult.validity_start)))
    available_end = db.scalar(select(func.max(StandardizedIesoTraAuctionResult.validity_end)))
    decision = _entitled(db, request, slug, available_start, available_end, params.get("start_date"), params.get("end_date"))
    if view == "TTC":
        stmt = select(StandardizedIesoTraTtc)
        if auction_type:
            stmt = stmt.where(StandardizedIesoTraTtc.auction_type == auction_type.upper())
        if path:
            stmt = stmt.where(StandardizedIesoTraTtc.path_name == path)
        stmt = stmt.order_by(StandardizedIesoTraTtc.publication_timestamp.desc(), StandardizedIesoTraTtc.path_name)
        rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
        has_more = len(rows) > limit
        rows = rows[:limit]
        data = [
            _row(
                dict(
                    auction_type=row.auction_type,
                    path=row.path_name,
                    forecast_ttc_mw=row.forecast_ttc_mw,
                    total_tr_available_mw=row.total_tr_available_mw,
                    validity_start=row.validity_start,
                    validity_end=row.validity_end,
                    publication_timestamp=row.publication_timestamp,
                    ttc_is_not_realized_flow=True,
                )
            )
            for row in rows
        ]
        return {
            "product": "Transmission Rights Auction & Congestion Value",
            "product_id": slug,
            "view": "TTC",
            "coverage": {"available_start": _jsonable(available_start), "available_end": _jsonable(available_end)},
            "pagination": {"limit": limit, "offset": offset, "has_more": has_more},
            "data": data,
        }
    if view == "CONGESTION":
        stmt = select(StandardizedIesoDaIntertieLmp).where(
            StandardizedIesoDaIntertieLmp.lmp_component == "External Congestion Price"
        )
        stmt = stmt.order_by(
            StandardizedIesoDaIntertieLmp.delivery_date.desc(),
            StandardizedIesoDaIntertieLmp.delivery_hour.desc(),
        )
        rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
        has_more = len(rows) > limit
        rows = rows[:limit]
        data = [
            _row(
                dict(
                    delivery_date=row.delivery_date,
                    delivery_hour=row.delivery_hour,
                    intertie_pl_name=row.intertie_pl_name,
                    lmp_component=row.lmp_component,
                    external_congestion_price=row.lmp,
                    hourly_external_congestion_spread_per_mw=None,
                    alignment_status="UNALIGNED",
                    currency="CAD",
                    unit="$/MWh",
                )
            )
            for row in rows
        ]
        return {
            "product": "Transmission Rights Auction & Congestion Value",
            "product_id": slug,
            "view": "CONGESTION",
            "coverage": {"available_start": _jsonable(available_start), "available_end": _jsonable(available_end)},
            "pagination": {"limit": limit, "offset": offset, "has_more": has_more},
            "data": data,
            "known_limitations": (
                "External Congestion Price is preserved as published. Spreads vs TRA injection/withdrawal "
                "zones are blocked until a governed exact mapping exists."
            ),
        }
    stmt = select(StandardizedIesoTraAuctionResult)
    if auction_type:
        stmt = stmt.where(StandardizedIesoTraAuctionResult.auction_type == auction_type.upper())
    if auction_round:
        stmt = stmt.where(StandardizedIesoTraAuctionResult.auction_round == str(auction_round))
    if path:
        stmt = stmt.where(StandardizedIesoTraAuctionResult.path_id == path)
    stmt = stmt.order_by(
        StandardizedIesoTraAuctionResult.publication_timestamp.desc(),
        StandardizedIesoTraAuctionResult.path_id,
    )
    rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
    has_more = len(rows) > limit
    rows = rows[:limit]
    peers = list(db.scalars(select(StandardizedIesoTraAuctionResult)).all())
    by_key = {(row.auction_name, row.path_id, row.auction_round): row for row in peers}
    data = []
    for row in rows:
        r1 = by_key.get((row.auction_name, row.path_id, "1"))
        r2 = by_key.get((row.auction_name, row.path_id, "2"))
        change = None
        if r1 and r2 and row.auction_type == "LT":
            change = auction_mcp_change(r2.auction_mcp, r1.auction_mcp)
        data.append(
            _row(
                dict(
                    auction_name=row.auction_name,
                    auction_type=row.auction_type,
                    auction_round=row.auction_round,
                    auction_period=row.validity_period,
                    injection_zone=row.injection_zone,
                    withdrawal_zone=row.withdrawal_zone,
                    path=row.path_id,
                    rights_awarded=row.rights_awarded_mw,
                    auction_mcp=row.auction_mcp,
                    forecast_ttc_mw=None,
                    rights_ttc_ratio_pct=rights_ttc_ratio_pct(row.rights_awarded_mw, None, aligned=False),
                    auction_mcp_change=change,
                    st_lt_mcp_spread=st_lt_mcp_spread(None, None, comparable=False),
                    settlement_claim_allowed=False,
                    charge_type="104",
                )
            )
        )
    return {
        "product": "Transmission Rights Auction & Congestion Value",
        "product_id": slug,
        "view": "AUCTION_RESULTS",
        "coverage": {"available_start": _jsonable(available_start), "available_end": _jsonable(available_end)},
        "pagination": {"limit": limit, "offset": offset, "has_more": has_more},
        "data": data,
        "settlement": {
            "charge_type": "104",
            "relationship_type": "DIRECT_INPUT",
            "public_reproducibility": "PARTIAL",
            "missing_public_inputs": "holding-specific TR quantity/position",
            "settlement_claim_allowed": False,
        },
    }


def _product_30(db: Session, request, slug: str, params: dict) -> dict:
    start_month = params.get("start_month")
    end_month = params.get("end_month")
    status = (params.get("status") or "BOTH").upper()
    limit = int(params.get("limit") or 500)
    offset = int(params.get("offset") or 0)
    available_start = db.scalar(select(func.min(CuratedTransmissionTariffPeakHourly.trading_date)))
    available_end = db.scalar(select(func.max(CuratedTransmissionTariffPeakHourly.trading_date)))
    decision = _entitled(db, request, slug, available_start, available_end, params.get("start_date"), params.get("end_date"))
    stmt = select(CuratedTransmissionTariffPeakHourly)
    if decision.entitled_history_start:
        stmt = stmt.where(CuratedTransmissionTariffPeakHourly.trading_date >= decision.entitled_history_start)
    if decision.entitled_history_end:
        stmt = stmt.where(CuratedTransmissionTariffPeakHourly.trading_date <= decision.entitled_history_end)
    if start_month:
        stmt = stmt.where(CuratedTransmissionTariffPeakHourly.year_month >= start_month.replace("-", "")[:6])
    if end_month:
        stmt = stmt.where(CuratedTransmissionTariffPeakHourly.year_month <= end_month.replace("-", "")[:6])
    stmt = stmt.order_by(
        CuratedTransmissionTariffPeakHourly.trading_date.desc(),
        CuratedTransmissionTariffPeakHourly.hour_ending.desc(),
    )
    rows = list(db.scalars(stmt.offset(offset).limit(limit + 1)).all())
    has_more = len(rows) > limit
    rows = rows[:limit]
    data = []
    for row in rows:
        payload = dict(
            trading_date=row.trading_date,
            hour=row.hour_ending,
            year_month=row.year_month,
            preliminary_system_demand_mw=row.preliminary_system_demand_mw,
            final_system_demand_mw=row.final_system_demand_mw,
            preliminary_to_final_adjustment_mw=row.preliminary_to_final_adjustment_mw,
            adjustment_pct=row.adjustment_pct,
            final_monthly_peak_mw=row.final_monthly_peak_mw,
            peak_hour_rank=row.peak_hour_rank,
            distance_from_monthly_peak_mw=row.distance_from_monthly_peak_mw,
            distance_from_monthly_peak_pct=row.distance_from_monthly_peak_pct,
            is_final_monthly_peak=row.is_final_monthly_peak,
            settlement_claim_allowed=False,
            charge_type="650",
        )
        if status == "PRELIMINARY":
            payload["final_system_demand_mw"] = None
        elif status == "FINAL":
            payload["preliminary_system_demand_mw"] = None
        data.append(_row(payload))
    return {
        "product": "Transmission Peak & Network Charge Intelligence",
        "product_id": slug,
        "status": status,
        "coverage": {"available_start": _jsonable(available_start), "available_end": _jsonable(available_end)},
        "pagination": {"limit": limit, "offset": offset, "has_more": has_more},
        "data": data,
        "settlement": {
            "charge_type": "650",
            "relationship_type": "CONTEXT",
            "public_reproducibility": "PARTIAL",
            "missing_public_inputs": "customer-specific metered billing-demand",
            "settlement_claim_allowed": False,
        },
    }


def certify_track_b1_products(session: Session) -> dict[str, str]:
    results = {}
    p28 = session.scalar(select(func.count()).select_from(CuratedTransmissionOutageCapacityImpact)) or 0
    p27_sched = session.scalar(select(func.count()).select_from(StandardizedIesoIntertieScheduleHourly)) or 0
    p27_flow = session.scalar(select(func.count()).select_from(StandardizedIesoIntertieFlow5min)) or 0
    p29_tra = session.scalar(select(func.count()).select_from(StandardizedIesoTraAuctionResult)) or 0
    p29_ttc = session.scalar(select(func.count()).select_from(StandardizedIesoTraTtc)) or 0
    p30 = session.scalar(select(func.count()).select_from(CuratedTransmissionTariffPeakHourly)) or 0
    verified_p28 = _mappings_verified(session, "ieso:dir:TxLimitsOutage0to2Days")
    for slug, code in TRACK_B1_SLUGS.items():
        row = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == slug))
        if row is None:
            results[slug] = "missing"
            continue
        if code == 28:
            ready = p28 > 0 and verified_p28
            reason = None if ready else "Outage-capacity vintages or verified mappings incomplete"
        elif code == 27:
            ready = False
            reason = "Direction/sign contract UNVERIFIED; utilization blocked"
            if p27_sched == 0 and p27_flow == 0:
                reason = "Intertie schedule/flow not ingested"
        elif code == 29:
            ready = p29_tra > 0 and p29_ttc > 0
            reason = None if ready else "TRA auction or TTC supporting asset empty"
        else:
            ready = p30 > 0
            reason = None if ready else "Tariff peak supporting asset empty"
        if ready:
            _promote_beta(session, row, code)
            results[slug] = "BETA"
        else:
            if row.lifecycle not in {"BETA", "LIVE"}:
                row.lifecycle = "VALIDATING" if (code == 27 and (p27_sched or p27_flow)) else row.lifecycle
                row.delivery_status = "WAITING_ON_SOURCE" if reason else row.delivery_status
                if code == 27 and (p27_sched or p27_flow):
                    row.status = "VALIDATING"
                    row.missing_sources = "Verified intertie sign/direction contract"
            results[slug] = row.lifecycle if row.lifecycle in {"BETA", "LIVE"} else f"held: {reason}"
    _seed_entitlements(session)
    return results


def _mappings_verified(session: Session, identity: str) -> bool:
    statuses = list(
        session.scalars(select(SourceFieldMapping.verification_status).where(SourceFieldMapping.source_dataset_identity == identity)).all()
    )
    return bool(statuses) and all(status == "VERIFIED" for status in statuses)


_LIMITATIONS = {
    27: (
        "Import and export schedules are published separately. Actual Flow is a signed source field. "
        "Publisher help for sign convention was not retrievable; utilization remains blocked. "
        "RT scheduling-limit zone names (MBSIN/MBSIX) are not auto-matched to schedule names (MANITOBA)."
    ),
    28: (
        "Capacity reduction is all-in-service OperatingLimit minus outage OperatingLimit for an exact InterfaceName. "
        "Negative reductions are preserved and flagged SOURCE_OR_SEMANTIC_EXCEPTION, not clamped. "
        "Every publication vintage is retained. AS_OF answers what IESO had published by a timestamp."
    ),
    29: (
        "Rights/TTC ratio is blocked until PathName and InjectionZone/WithdrawalZone are exactly aligned. "
        "DA External Congestion Price is ingested; path-priced spreads are blocked without a governed map. "
        "CT104 is SETTLEMENT_LINKED. Participant TR payment is not publicly reproducible."
    ),
    30: (
        "Quantity is published in kW; MW is quantity_kw/1000. Not Real-time Ontario Demand. "
        "CT650 customer network charge is not publicly reproducible without billing-demand. "
        "No delivery-point reconstruction is attempted."
    ),
}

_METHODOLOGY = {
    27: "Preserve published Import, Export, and 5-minute Flow. Utilization requires a VERIFIED direction contract.",
    28: "Join outage OperatingLimit to all-in-service OperatingLimit on exact InterfaceName. Sequence vintages by CreatedAt.",
    29: "TRA TRMWPurchased and PurchasedPrice are [P]. ExpectedATC is stored as forecast_ttc_mw. Ratio requires certified path alignment.",
    30: "Align preliminary and final hourly Quantity(kw) on trading date × hour. Monthly peak is MAX(final MW).",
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
    row.known_limitations = _LIMITATIONS[code]
    if code == 28:
        start = session.scalar(select(func.min(CuratedTransmissionOutageCapacityImpact.publication_timestamp)))
        end = session.scalar(select(func.max(CuratedTransmissionOutageCapacityImpact.publication_timestamp)))
        vintages = session.scalar(select(func.count()).select_from(CuratedTransmissionOutageCapacityImpact)) or 0
        row.history = f"Outage-limit vintages {start} to {end}; {vintages} interface-vintage rows retained."
        row.freshness = "as published"
        row.existing_coverage = f"{start}/{end}" if start and end else None
    elif code == 27:
        start = session.scalar(select(func.min(StandardizedIesoIntertieScheduleHourly.market_date)))
        end = session.scalar(select(func.max(StandardizedIesoIntertieScheduleHourly.market_date)))
        row.history = f"Intertie schedule/flow {start} to {end}."
        row.freshness = "hourly/5-minute"
        row.existing_coverage = f"{start}/{end}" if start and end else None
    elif code == 29:
        start = session.scalar(select(func.min(StandardizedIesoTraAuctionResult.validity_start)))
        end = session.scalar(select(func.max(StandardizedIesoTraAuctionResult.validity_end)))
        row.history = f"TRA validity {start} to {end}."
        row.freshness = "auction cycle"
        row.existing_coverage = f"{start}/{end}" if start and end else None
    else:
        start = session.scalar(select(func.min(CuratedTransmissionTariffPeakHourly.trading_date)))
        end = session.scalar(select(func.max(CuratedTransmissionTariffPeakHourly.trading_date)))
        row.history = f"Tariff peak hours {start} to {end}."
        row.freshness = "monthly peak cycle"
        row.existing_coverage = f"{start}/{end}" if start and end else None


def _seed_entitlements(session: Session) -> None:
    for slug in TRACK_B1_SLUGS:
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


def track_b1_admin_snapshot(session: Session) -> dict:
    products = []
    for row in session.scalars(
        select(ConsumerProduct).where(ConsumerProduct.product_code.between(27, 30)).order_by(ConsumerProduct.product_code)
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
                "quality_status": row.quality_status,
                "missing_sources": row.missing_sources,
            }
        )
    sign = session.scalar(select(IntertieSignConvention).limit(1))
    backfill = [
        {
            "adapter_key": row.adapter_key,
            "files_discovered": row.files_discovered,
            "files_known": row.files_known,
            "files_failed": row.files_failed,
            "files_parsed": row.files_parsed,
            "records_published": row.records_published,
            "earliest_period": row.earliest_period,
            "latest_period": row.latest_period,
        }
        for row in session.scalars(select(TrackB1BackfillProgress).order_by(TrackB1BackfillProgress.adapter_key))
    ]
    return {
        "products": products,
        "all_in_service_rows": session.scalar(
            select(func.count()).select_from(StandardizedIesoTxLimitInterface).where(
                StandardizedIesoTxLimitInterface.source_family == "all_in_service"
            )
        ) or 0,
        "outage_d0_2_rows": session.scalar(
            select(func.count()).select_from(StandardizedIesoTxLimitInterface).where(
                StandardizedIesoTxLimitInterface.source_family == "outage_d0_2"
            )
        ) or 0,
        "outage_d3_34_rows": session.scalar(
            select(func.count()).select_from(StandardizedIesoTxLimitInterface).where(
                StandardizedIesoTxLimitInterface.source_family == "outage_d3_34"
            )
        ) or 0,
        "product_28_rows": session.scalar(select(func.count()).select_from(CuratedTransmissionOutageCapacityImpact)) or 0,
        "intertie_schedule_rows": session.scalar(select(func.count()).select_from(StandardizedIesoIntertieScheduleHourly)) or 0,
        "intertie_flow_rows": session.scalar(select(func.count()).select_from(StandardizedIesoIntertieFlow5min)) or 0,
        "intertie_limit_rows": session.scalar(select(func.count()).select_from(StandardizedIesoIntertieLimit)) or 0,
        "tra_auction_rows": session.scalar(select(func.count()).select_from(StandardizedIesoTraAuctionResult)) or 0,
        "tra_ttc_rows": session.scalar(select(func.count()).select_from(StandardizedIesoTraTtc)) or 0,
        "da_intertie_lmp_rows": session.scalar(select(func.count()).select_from(StandardizedIesoDaIntertieLmp)) or 0,
        "ttdc_rows": session.scalar(select(func.count()).select_from(CuratedTransmissionTariffPeakHourly)) or 0,
        "direction_verification": sign.verification_status if sign else "UNVERIFIED",
        "positive_flow_meaning": sign.positive_flow_meaning if sign else None,
        "negative_flow_meaning": sign.negative_flow_meaning if sign else None,
        "backfill": backfill,
        "orphaned_or_interrupted_runs": [
            {
                "id": str(row.id),
                "adapter_key": row.adapter_key,
                "status": row.status,
                "lifecycle": (row.extra or {}).get("lifecycle") if isinstance(row.extra, dict) else None,
                "interruption_reason": (row.extra or {}).get("interruption_reason") if isinstance(row.extra, dict) else None,
                "ingest_success": row.ingest_success,
                "ingest_failed": row.ingest_failed,
            }
            for row in session.scalars(
                select(CaptureRun)
                .where(
                    or_(
                        CaptureRun.adapter_key.like("ieso-tx-%"),
                        CaptureRun.adapter_key.like("ieso-intertie-%"),
                        CaptureRun.adapter_key.like("ieso-tra-%"),
                        CaptureRun.adapter_key.like("ieso-da-intertie-%"),
                        CaptureRun.adapter_key.like("ieso-ttdc-%"),
                    )
                )
                .order_by(CaptureRun.attempted_at.desc())
            )
        ],
    }
