"""Parse IESO Transmission Rights auction and TTC XML, plus DA Intertie LMP.

Verified 2026-08-26 from live TRA / TTC / DAHourlyIntertieLMP files.

TRA post-auction:
  AuctionName, AuctionRoundNumber, AuctionRoundCloseDate, ValidityPeriod
  AuctionSalesSummary/InjectionZone
  AuctionSalesSummary/WithdrawalZone
  AuctionSalesSummary/TRMWPurchased
  AuctionSalesSummary/PurchasedPrice

TTC pre-auction:
  ValidityPeriodStart, ValidityPeriodEnd, PublishDate
  ReportLineItem/PathName
  ReportLineItem/ExpectedATC   <- stored as forecast_ttc_mw source field ExpectedATC
  ReportLineItem/TotalTRAvailable

DA Intertie LMP components include 'External Congestion Price'.
IntertiePLName is not auto-matched to TRA InjectionZone/WithdrawalZone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from data_platform.exceptions import InvalidSourceContentError
from data_platform.ingestion.sources.ieso.totals_parser import _child, _children, _text, parse_created_at, parse_mw

import xml.etree.ElementTree as ET

TRA_SOURCE_FIELDS = {
    "auction_name": "DocBody/AuctionName",
    "auction_round_number": "DocBody/AuctionRoundNumber",
    "auction_round_close_date": "DocBody/AuctionRoundCloseDate",
    "validity_period": "DocBody/ValidityPeriod",
    "injection_zone": "AuctionSalesSummary/InjectionZone",
    "withdrawal_zone": "AuctionSalesSummary/WithdrawalZone",
    "rights_awarded_mw": "AuctionSalesSummary/TRMWPurchased",
    "auction_mcp": "AuctionSalesSummary/PurchasedPrice",
}

TTC_SOURCE_FIELDS = {
    "validity_period_start": "DocBody/ValidityPeriodStart",
    "validity_period_end": "DocBody/ValidityPeriodEnd",
    "publish_date": "DocBody/PublishDate",
    "path_name": "ReportLineItem/PathName",
    "forecast_ttc_mw": "ReportLineItem/ExpectedATC",
    "total_tr_available_mw": "ReportLineItem/TotalTRAvailable",
}

LMP_SOURCE_FIELDS = {
    "delivery_date": "DocBody/DeliveryDate",
    "intertie_pl_name": "IntertieLMPrice/IntertiePLName",
    "lmp_component": "Components/LMPComponent",
    "delivery_hour": "HourlyLMP/DeliveryHour",
    "lmp": "HourlyLMP/LMP",
}


@dataclass
class ParsedTraAuction:
    created_at: datetime
    auction_name: str
    auction_type: str
    auction_round: str
    auction_round_close_date: datetime | None
    validity_period: str | None
    validity_start: date | None
    validity_end: date | None
    doc_title: str | None
    rows: list[dict] = field(default_factory=list)


@dataclass
class ParsedTraTtc:
    created_at: datetime
    auction_type: str
    validity_start: date | None
    validity_end: date | None
    publish_date: date | None
    doc_title: str | None
    rows: list[dict] = field(default_factory=list)


@dataclass
class ParsedDaIntertieLmp:
    created_at: datetime
    delivery_date: date
    doc_title: str | None
    rows: list[dict] = field(default_factory=list)


def _auction_type_from_name(auction_name: str | None, fallback: str) -> str:
    if auction_name and auction_name.upper().startswith("LT"):
        return "LT"
    if auction_name and auction_name.upper().startswith("ST"):
        return "ST"
    return fallback


def _period_bounds(raw: str | None) -> tuple[date | None, date | None]:
    if not raw or " - " not in raw:
        return None, None
    left, right = raw.split(" - ", 1)
    try:
        return date.fromisoformat(left.strip()), date.fromisoformat(right.strip())
    except ValueError:
        return None, None


def parse_tra_auction_xml(payload: bytes, *, auction_type_hint: str, auction_round_hint: str) -> ParsedTraAuction:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"TRA auction XML is not well-formed: {exc}") from exc
    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("TRA auction XML missing DocHeader/DocBody.")
    created_raw = _text(_child(header, "CreatedAt"))
    if not created_raw:
        raise InvalidSourceContentError("TRA auction XML missing CreatedAt.")
    auction_name = _text(_child(body, "AuctionName")) or ""
    round_raw = _text(_child(body, "AuctionRoundNumber"))
    close_raw = _text(_child(body, "AuctionRoundCloseDate"))
    validity = _text(_child(body, "ValidityPeriod"))
    start, end = _period_bounds(validity)
    close_at = None
    if close_raw:
        close_at = parse_created_at(close_raw)
    rows = []
    for item in _children(body, "AuctionSalesSummary"):
        injection = _text(_child(item, "InjectionZone"))
        withdrawal = _text(_child(item, "WithdrawalZone"))
        if not injection or not withdrawal:
            continue
        rows.append(
            {
                "injection_zone": injection,
                "withdrawal_zone": withdrawal,
                "path_id": f"{injection}->{withdrawal}",
                "rights_awarded_mw": parse_mw(_text(_child(item, "TRMWPurchased"))),
                "auction_mcp": parse_mw(_text(_child(item, "PurchasedPrice"))),
            }
        )
    return ParsedTraAuction(
        created_at=parse_created_at(created_raw),
        auction_name=auction_name,
        auction_type=_auction_type_from_name(auction_name, auction_type_hint),
        auction_round=round_raw or auction_round_hint,
        auction_round_close_date=close_at,
        validity_period=validity,
        validity_start=start,
        validity_end=end,
        doc_title=_text(_child(header, "DocTitle")),
        rows=rows,
    )


def parse_tra_ttc_xml(payload: bytes, *, auction_type: str) -> ParsedTraTtc:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"TRA TTC XML is not well-formed: {exc}") from exc
    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("TRA TTC XML missing DocHeader/DocBody.")
    created_raw = _text(_child(header, "CreatedAt"))
    if not created_raw:
        raise InvalidSourceContentError("TRA TTC XML missing CreatedAt.")
    start_raw = _text(_child(body, "ValidityPeriodStart"))
    end_raw = _text(_child(body, "ValidityPeriodEnd"))
    publish_raw = _text(_child(body, "PublishDate"))
    rows = []
    for item in _children(body, "ReportLineItem"):
        path_name = _text(_child(item, "PathName"))
        if not path_name:
            continue
        rows.append(
            {
                "path_name": path_name,
                "forecast_ttc_mw": parse_mw(_text(_child(item, "ExpectedATC"))),
                "total_tr_available_mw": parse_mw(_text(_child(item, "TotalTRAvailable"))),
                "total_tr_sold_mw": parse_mw(_text(_child(item, "TotalTRSold"))),
                "notes": _text(_child(item, "Notes")),
            }
        )
    return ParsedTraTtc(
        created_at=parse_created_at(created_raw),
        auction_type=auction_type,
        validity_start=date.fromisoformat(start_raw) if start_raw else None,
        validity_end=date.fromisoformat(end_raw) if end_raw else None,
        publish_date=date.fromisoformat(publish_raw) if publish_raw else None,
        doc_title=_text(_child(header, "DocTitle")),
        rows=rows,
    )


def parse_da_intertie_lmp_xml(payload: bytes) -> ParsedDaIntertieLmp:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"DA Intertie LMP XML is not well-formed: {exc}") from exc
    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("DA Intertie LMP XML missing DocHeader/DocBody.")
    created_raw = _text(_child(header, "CreatedAt"))
    date_raw = _text(_child(body, "DeliveryDate"))
    if not created_raw or not date_raw:
        raise InvalidSourceContentError("DA Intertie LMP XML missing CreatedAt or DeliveryDate.")
    rows = []
    for loc in _children(body, "IntertieLMPrice"):
        pl_name = _text(_child(loc, "IntertiePLName"))
        if not pl_name:
            continue
        for block in _children(loc, "Components"):
            component = _text(_child(block, "LMPComponent"))
            for hour in _children(block, "HourlyLMP"):
                delivery_hour = _text(_child(hour, "DeliveryHour"))
                if delivery_hour is None:
                    continue
                rows.append(
                    {
                        "intertie_pl_name": pl_name,
                        "lmp_component": component,
                        "delivery_hour": int(delivery_hour),
                        "lmp": parse_mw(_text(_child(hour, "LMP"))),
                        "flag": _text(_child(hour, "Flag")),
                    }
                )
    return ParsedDaIntertieLmp(
        created_at=parse_created_at(created_raw),
        delivery_date=date.fromisoformat(date_raw),
        doc_title=_text(_child(header, "DocTitle")),
        rows=rows,
    )


def rights_ttc_ratio_pct(rights_awarded_mw, forecast_ttc_mw, *, aligned: bool):
    if not aligned:
        return None
    if rights_awarded_mw is None or forecast_ttc_mw in (None, 0, 0.0):
        return None
    return float(rights_awarded_mw) / float(forecast_ttc_mw) * 100.0


def auction_mcp_change(round_2_mcp, round_1_mcp):
    if round_1_mcp is None or round_2_mcp is None:
        return None
    return float(round_2_mcp) - float(round_1_mcp)


def st_lt_mcp_spread(st_mcp, lt_mcp, *, comparable: bool):
    if not comparable or st_mcp is None or lt_mcp is None:
        return None
    return float(st_mcp) - float(lt_mcp)
