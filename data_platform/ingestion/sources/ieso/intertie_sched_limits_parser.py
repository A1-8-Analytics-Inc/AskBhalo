"""Parse IESO Real-time / DA / PD Intertie Scheduling Limits XML.

Verified 2026-08-26 from PUB_RealtimeIntertieSchedLimits.xml:

  DocHeader/CreatedAt
  DocBody/DeliveryDate
  DocBody/DeliveryHour
  IntertieZonalEnergies/IntertieZoneName
  IntervalEnergies/PriceType
  IntervalEnergy/Interval
  IntervalEnergy/EnergyMW
  IntervalEnergy/Flag

DA/PD variants publish HourlyEnergy/EnergyMW instead of 5-minute intervals.

IntertieZoneName values (MBSIN/MBSIX) are distinct from Intertie Schedule and
Flow names (MANITOBA). Do not auto-match. EnergyMW is stored as published,
including negative values; it is not collapsed to a generic intertie_limit_mw.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from data_platform.exceptions import InvalidSourceContentError
from data_platform.ingestion.sources.ieso.totals_parser import _child, _children, _text, parse_created_at, parse_delivery_date, parse_mw

import xml.etree.ElementTree as ET

SOURCE_FIELD_NAMES = {
    "created_at": "DocHeader/CreatedAt",
    "delivery_date": "DocBody/DeliveryDate",
    "delivery_hour": "DocBody/DeliveryHour",
    "intertie_zone_name": "IntertieZonalEnergies/IntertieZoneName",
    "price_type": "IntervalEnergies/PriceType",
    "interval_number": "IntervalEnergy/Interval",
    "limit_mw": "IntervalEnergy/EnergyMW",
    "flag": "IntervalEnergy/Flag",
    "hourly_limit_mw": "HourlyEnergy/EnergyMW",
}


@dataclass
class ParsedIntertieSchedLimits:
    created_at: datetime
    delivery_date: date
    delivery_hour: int | None
    doc_title: str | None
    grain: str
    rows: list[dict] = field(default_factory=list)


def parse_intertie_sched_limits_xml(payload: bytes) -> ParsedIntertieSchedLimits:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"Intertie scheduling limits XML is not well-formed: {exc}") from exc
    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("Intertie scheduling limits XML missing DocHeader/DocBody.")
    created_raw = _text(_child(header, "CreatedAt"))
    date_raw = _text(_child(body, "DeliveryDate"))
    if not created_raw or not date_raw:
        raise InvalidSourceContentError("Intertie scheduling limits XML missing CreatedAt or DeliveryDate.")
    hour_raw = _text(_child(body, "DeliveryHour"))
    rows: list[dict] = []
    grain = "HOURLY"
    for zone in _children(body, "IntertieZonalEnergies"):
        name = _text(_child(zone, "IntertieZoneName"))
        if not name:
            continue
        interval_block = _child(zone, "IntervalEnergies")
        hourly_block = _child(zone, "HourlyEnergies") or _child(zone, "HourlyEnergy")
        if interval_block is not None:
            grain = "5_MINUTE"
            price_type = _text(_child(interval_block, "PriceType"))
            for item in _children(interval_block, "IntervalEnergy"):
                interval = _text(_child(item, "Interval"))
                if interval is None:
                    continue
                rows.append(
                    {
                        "intertie_zone_name": name,
                        "price_type": price_type,
                        "interval_number": int(interval),
                        "hour_ending": int(hour_raw) if hour_raw else None,
                        "limit_mw": parse_mw(_text(_child(item, "EnergyMW"))),
                        "flag": _text(_child(item, "Flag")),
                    }
                )
        else:
            energy_nodes = []
            if hourly_block is not None and hourly_block.tag.split("}")[-1] == "HourlyEnergy":
                energy_nodes = [hourly_block]
            elif hourly_block is not None:
                energy_nodes = _children(hourly_block, "HourlyEnergy")
            else:
                energy_nodes = _children(zone, "HourlyEnergy")
            price_type = _text(_child(hourly_block, "PriceType")) if hourly_block is not None else None
            for item in energy_nodes:
                rows.append(
                    {
                        "intertie_zone_name": name,
                        "price_type": price_type or _text(_child(item, "PriceType")),
                        "interval_number": None,
                        "hour_ending": int(_text(_child(item, "DeliveryHour")) or hour_raw or 0) or None,
                        "limit_mw": parse_mw(_text(_child(item, "EnergyMW"))),
                        "flag": _text(_child(item, "Flag")),
                    }
                )
    return ParsedIntertieSchedLimits(
        created_at=parse_created_at(created_raw),
        delivery_date=parse_delivery_date(date_raw),
        delivery_hour=int(hour_raw) if hour_raw else None,
        doc_title=_text(_child(header, "DocTitle")),
        grain=grain,
        rows=rows,
    )
