"""Parse IESO Industrial Load by Sector XML after live schema verification.

Verified publisher paths (PUB_IndustrLoadBySector.xml, Aug 2026):

  DocHeader/CreatedAt
  DocBody/ReportMonth                 (YYYYMM)
  DocBody/AQEW/DeliveryDate
  DocBody/AQEW/AQEW_Hour/Hour
  QtyDirectConnect, QtyLdc,
  QtyElecPower, QtyIronSteel, QtyManufactr, QtyMetalOre,
  QtyMotorVehicle, QtyOtherIndstr, QtyPetroCoal, QtyPulpPaper

Native source grain is hourly within a report month. The commercial product
is monthly. Directly Connected Load is a distinct [P] measure and must not
be reconstructed as SUM(sector rows).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

import xml.etree.ElementTree as ET

from data_platform.exceptions import InvalidSourceContentError
from data_platform.ingestion.sources.ieso.totals_parser import _child, _children, _local, _text, parse_created_at, parse_mw

FORMULA_VERSION = "1.0.0"
SECTOR_CAVEAT = (
    "Sector classification reflects the general nature of participant business "
    "and does not necessarily describe every activity at a facility or site."
)

LEAF_SECTORS = {
    "QtyElecPower": ("electric_power", "Electric Power Generation, Transmission and Distribution"),
    "QtyIronSteel": ("iron_steel", "Iron and Steel"),
    "QtyManufactr": ("manufacturing", "Manufacturing"),
    "QtyMetalOre": ("metal_ore", "Metal Ore Mining"),
    "QtyMotorVehicle": ("motor_vehicle", "Motor Vehicle Manufacturing"),
    "QtyOtherIndstr": ("other_industrial", "Other Industrial"),
    "QtyPetroCoal": ("petroleum_coal", "Petroleum and Coal Products"),
    "QtyPulpPaper": ("pulp_paper", "Pulp and Paper"),
}

PUBLISHER_TOTALS = {
    "QtyDirectConnect": ("directly_connected", "Directly Connected Load", "DIRECTLY_CONNECTED_TOTAL"),
    "QtyLdc": ("ldc", "LDC Load", "OTHER"),
}

ALL_QUANTITY_TAGS = {**{tag: (sid, name, "LEAF_SECTOR") for tag, (sid, name) in LEAF_SECTORS.items()}, **PUBLISHER_TOTALS}


@dataclass
class ParsedIndustrialReport:
    created_at: datetime
    report_month: str
    hours: list[dict] = field(default_factory=list)


def _parse_report_month(raw: str) -> str:
    value = raw.strip()
    if len(value) != 6 or not value.isdigit():
        raise InvalidSourceContentError(f"Unexpected Industrial ReportMonth: {raw}")
    return value


def parse_industrial_xml(payload: bytes) -> ParsedIndustrialReport:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"Industrial XML is not well formed: {exc}") from exc
    if _local(root.tag) != "Document":
        raise InvalidSourceContentError(f"Expected Industrial Document root, got {_local(root.tag)}")
    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("Industrial XML missing DocHeader or DocBody")
    created_raw = _text(_child(header, "CreatedAt"))
    month_raw = _text(_child(body, "ReportMonth"))
    if created_raw is None or month_raw is None:
        raise InvalidSourceContentError("Industrial XML missing CreatedAt or ReportMonth")
    created_at = parse_created_at(created_raw)
    report_month = _parse_report_month(month_raw)
    hours: list[dict] = []
    for block in _children(body, "AQEW"):
        delivery_raw = _text(_child(block, "DeliveryDate"))
        if delivery_raw is None:
            continue
        delivery_date = date.fromisoformat(delivery_raw)
        for hour_node in _children(block, "AQEW_Hour"):
            hour_raw = _text(_child(hour_node, "Hour"))
            if hour_raw is None:
                continue
            hour_ending = int(hour_raw)
            for tag, (sector_id, sector_name, role) in ALL_QUANTITY_TAGS.items():
                hours.append(
                    {
                        "report_month": report_month,
                        "delivery_date": delivery_date,
                        "hour_ending": hour_ending,
                        "sector_id": sector_id,
                        "sector_name": sector_name,
                        "source_field": tag,
                        "aggregation_role": role,
                        "reported_load_mwh": parse_mw(_text(_child(hour_node, tag))),
                        "population_scope": "IESO industrial load by NAICS-inspired sector assignment",
                        "naics_context": SECTOR_CAVEAT,
                        "forecast_created_at": created_at,
                    }
                )
    return ParsedIndustrialReport(created_at=created_at, report_month=report_month, hours=hours)


def mom_growth_pct(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous == 0:
        return None
    return (float(current) - float(previous)) / float(previous) * 100.0


def sector_share_pct(sector_mwh: float | None, exclusive_total_mwh: float | None) -> float | None:
    if sector_mwh is None or exclusive_total_mwh is None or exclusive_total_mwh == 0:
        return None
    return float(sector_mwh) / float(exclusive_total_mwh) * 100.0
