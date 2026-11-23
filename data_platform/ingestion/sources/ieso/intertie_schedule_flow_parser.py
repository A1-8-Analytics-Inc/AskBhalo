"""Parse IESO Intertie Schedule and Flow Report XML.

Verified 2026-08-26 from PUB_IntertieScheduleFlow.xml
(namespace http://www.theIMO.com/schema):

  IMODocHeader/CreatedAt
  IMODocBody/Date
  IntertieZone/IntertieZoneName
  Schedules/Schedule/Hour
  Schedules/Schedule/Import
  Schedules/Schedule/Export
  Actuals/Actual/Hour
  Actuals/Actual/Interval
  Actuals/Actual/Flow

Import and Export are published separately. Flow is a signed Actual field.
Positive/negative flow meaning is UNVERIFIED until publisher documentation
confirms it. Do not infer sign from sample values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from data_platform.exceptions import InvalidSourceContentError
from data_platform.ingestion.sources.ieso.totals_parser import _child, _children, _text, parse_created_at, parse_mw

import xml.etree.ElementTree as ET

SOURCE_FIELD_NAMES = {
    "created_at": "IMODocHeader/CreatedAt",
    "market_date": "IMODocBody/Date",
    "intertie_zone_name": "IntertieZone/IntertieZoneName",
    "scheduled_import_mw": "Schedules/Schedule/Import",
    "scheduled_export_mw": "Schedules/Schedule/Export",
    "hour_ending": "Schedules/Schedule/Hour",
    "interval_number": "Actuals/Actual/Interval",
    "actual_flow_mw": "Actuals/Actual/Flow",
}


@dataclass
class ParsedIntertieScheduleFlow:
    created_at: datetime
    market_date: date
    doc_title: str | None
    schedules: list[dict] = field(default_factory=list)
    flows: list[dict] = field(default_factory=list)


def parse_intertie_schedule_flow_xml(payload: bytes) -> ParsedIntertieScheduleFlow:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"Intertie Schedule and Flow XML is not well-formed: {exc}") from exc
    header = _child(root, "IMODocHeader") or _child(root, "DocHeader")
    body = _child(root, "IMODocBody") or _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("Intertie Schedule and Flow XML missing header/body.")
    created_raw = _text(_child(header, "CreatedAt"))
    date_raw = _text(_child(body, "Date"))
    if not created_raw or not date_raw:
        raise InvalidSourceContentError("Intertie Schedule and Flow XML missing CreatedAt or Date.")
    created_at = parse_created_at(created_raw)
    market_date = date.fromisoformat(date_raw)
    schedules: list[dict] = []
    flows: list[dict] = []
    for zone in _children(body, "IntertieZone"):
        name = _text(_child(zone, "IntertieZoneName"))
        if not name:
            continue
        sched_block = _child(zone, "Schedules")
        if sched_block is not None:
            for row in _children(sched_block, "Schedule"):
                hour = _text(_child(row, "Hour"))
                if hour is None:
                    continue
                scheduled_import = parse_mw(_text(_child(row, "Import")))
                scheduled_export = parse_mw(_text(_child(row, "Export")))
                net_published = parse_mw(_text(_child(row, "Net")))
                schedules.append(
                    {
                        "intertie_zone_name": name,
                        "hour_ending": int(hour),
                        "scheduled_import_mw": scheduled_import,
                        "scheduled_export_mw": scheduled_export,
                        "net_schedule_mw": net_published,
                        "recomputed_net_schedule_mw": recomputed_net_schedule_mw(scheduled_import, scheduled_export),
                    }
                )
        actuals = _child(zone, "Actuals")
        if actuals is not None:
            for row in _children(actuals, "Actual"):
                hour = _text(_child(row, "Hour"))
                interval = _text(_child(row, "Interval"))
                if hour is None or interval is None:
                    continue
                flows.append(
                    {
                        "intertie_zone_name": name,
                        "hour_ending": int(hour),
                        "interval_number": int(interval),
                        "actual_flow_mw": parse_mw(_text(_child(row, "Flow"))),
                    }
                )
    return ParsedIntertieScheduleFlow(
        created_at=created_at,
        market_date=market_date,
        doc_title=_text(_child(header, "DocTitle")),
        schedules=schedules,
        flows=flows,
    )


def recomputed_net_schedule_mw(scheduled_import_mw, scheduled_export_mw):
    """QA-only. Does not replace a publisher net schedule."""
    if scheduled_import_mw is None or scheduled_export_mw is None:
        return None
    return float(scheduled_import_mw) - float(scheduled_export_mw)


def schedule_flow_deviation_mw(actual_flow_mw, net_schedule_mw):
    if actual_flow_mw is None or net_schedule_mw is None:
        return None
    return float(actual_flow_mw) - float(net_schedule_mw)


def directional_limit_utilization_pct(actual_flow_mw, applicable_limit_mw, *, direction_verified: bool):
    if not direction_verified:
        return None
    if actual_flow_mw is None or applicable_limit_mw in (None, 0, 0.0):
        return None
    return abs(float(actual_flow_mw)) / float(applicable_limit_mw) * 100.0
