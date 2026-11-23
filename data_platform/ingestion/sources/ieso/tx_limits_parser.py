"""Parse IESO Transmission Facility All-in-Service and Outage Limits XML.

Verified 2026-08-26 from live reports-public.ieso.ca files:

  DocHeader/CreatedAt
  DocBody/DateRangeStart
  DocBody/DateRangeEnd
  TransmissionFacilityData/TransmissionFacility
  InterfaceData/InterfaceName
  InterfaceData/IssueDate
  InterfaceData/StartDate
  InterfaceData/EndDate
  InterfaceData/OperatingLimit
  InterfaceData/Comments

Do not invent a generic undirected intertie_limit_mw. OperatingLimit is the
publisher interface operating limit for the named interface and window.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from data_platform.exceptions import InvalidSourceContentError
from data_platform.ingestion.sources.ieso.time_model import EST
from data_platform.ingestion.sources.ieso.totals_parser import _child, _children, _local, _text, parse_created_at, parse_mw

import xml.etree.ElementTree as ET

INTERFACE_CODE_RE = re.compile(r"\[([^\]]+)\]\s*$")
FORMULA_VERSION = "1.0.0"

SOURCE_FIELD_NAMES = {
    "created_at": "DocHeader/CreatedAt",
    "date_range_start": "DocBody/DateRangeStart",
    "date_range_end": "DocBody/DateRangeEnd",
    "transmission_facility": "TransmissionFacilityData/TransmissionFacility",
    "interface_name": "InterfaceData/InterfaceName",
    "issue_date": "InterfaceData/IssueDate",
    "start_date": "InterfaceData/StartDate",
    "end_date": "InterfaceData/EndDate",
    "operating_limit_mw": "InterfaceData/OperatingLimit",
    "comments": "InterfaceData/Comments",
}

HORIZON_BY_KIND = {
    "all_in_service": "ALL_IN_SERVICE",
    "outage_d0_2": "D0_2",
    "outage_d3_34": "D3_34",
}


@dataclass
class ParsedTxLimitsReport:
    created_at: datetime
    date_range_start: datetime | None
    date_range_end: datetime | None
    doc_title: str | None
    source_family: str
    outage_horizon: str
    rows: list[dict] = field(default_factory=list)


def parse_ieso_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        return value.replace(tzinfo=EST)
    return value


def interface_code(name: str) -> str | None:
    match = INTERFACE_CODE_RE.search(name.strip())
    return match.group(1) if match else None


def parse_tx_limits_xml(payload: bytes, *, source_family: str) -> ParsedTxLimitsReport:
    if source_family not in HORIZON_BY_KIND:
        raise InvalidSourceContentError(f"Unknown TxLimits family '{source_family}'.")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"TxLimits XML is not well-formed: {exc}") from exc
    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("TxLimits XML missing DocHeader/DocBody.")
    created_raw = _text(_child(header, "CreatedAt"))
    if not created_raw:
        raise InvalidSourceContentError("TxLimits XML missing CreatedAt.")
    created_at = parse_created_at(created_raw)
    rows: list[dict] = []
    for facility_block in _children(body, "TransmissionFacilityData"):
        facility = _text(_child(facility_block, "TransmissionFacility"))
        for item in _children(facility_block, "InterfaceData"):
            name = _text(_child(item, "InterfaceName"))
            if not name:
                continue
            rows.append(
                {
                    "transmission_facility": facility,
                    "interface_name": name,
                    "interface_code": interface_code(name),
                    "issue_date": parse_ieso_datetime(_text(_child(item, "IssueDate"))),
                    "start_date": parse_ieso_datetime(_text(_child(item, "StartDate"))),
                    "end_date": parse_ieso_datetime(_text(_child(item, "EndDate"))),
                    "operating_limit_mw": parse_mw(_text(_child(item, "OperatingLimit"))),
                    "comments": _text(_child(item, "Comments")),
                    "publication_timestamp": created_at,
                }
            )
    return ParsedTxLimitsReport(
        created_at=created_at,
        date_range_start=parse_ieso_datetime(_text(_child(body, "DateRangeStart"))),
        date_range_end=parse_ieso_datetime(_text(_child(body, "DateRangeEnd"))),
        doc_title=_text(_child(header, "DocTitle")),
        source_family=source_family,
        outage_horizon=HORIZON_BY_KIND[source_family],
        rows=rows,
    )


def capacity_reduction_mw(all_in_service_limit_mw, outage_limit_mw):
    if all_in_service_limit_mw is None or outage_limit_mw is None:
        return None
    return float(all_in_service_limit_mw) - float(outage_limit_mw)


def pct_or_null(numerator, denominator):
    if numerator is None or denominator in (None, 0, 0.0):
        return None
    return float(numerator) / float(denominator) * 100.0


def capacity_reduction_pct(reduction_mw, all_in_service_limit_mw):
    return pct_or_null(reduction_mw, all_in_service_limit_mw)


def remaining_capability_pct(outage_limit_mw, all_in_service_limit_mw):
    return pct_or_null(outage_limit_mw, all_in_service_limit_mw)


def negative_reduction_flag(reduction_mw) -> str | None:
    if reduction_mw is not None and reduction_mw < 0:
        return "SOURCE_OR_SEMANTIC_EXCEPTION"
    return None
