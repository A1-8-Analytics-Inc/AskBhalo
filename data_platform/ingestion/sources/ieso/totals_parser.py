"""Parse IESO Day-Ahead, Pre-dispatch, and Real-time Totals XML reports.

Field names come from the live publisher schema. Unknown MarketQuantity
values are retained in `quantities` rather than invented as first-class columns.
CreatedAt has no timezone in the XML; Ask Bhalo treats it as EST (ADR-005)
unless a source-specific timezone is later documented.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from data_platform.exceptions import InvalidSourceContentError, UnexpectedSchemaError
from data_platform.ingestion.sources.ieso.time_model import EST, hour_ending_to_intervals

NS = {"ieso": "http://www.ieso.ca/schema"}
REALTIME_INTERVAL_MINUTES = 5
REALTIME_INTERVALS_PER_HOUR = 12

QUANTITY_COLUMNS = {
    "Total Energy": "total_energy_mw",
    "Total Loss": "total_loss_mw",
    "Total Load": "total_load_mw",
    "Total Dispatch Load": "dispatchable_load_mw",
    "Total Dispatchable Load Scheduled OFF": "dispatchable_load_mw",
    "Total Dispatch Load Scheduled OFF": "dispatchable_load_mw",
    "Total 10S": "total_10s_mw",
    "Total 10N": "total_10n_mw",
    "Total 30R": "total_30r_mw",
    "ONTARIO DEMAND": "ontario_demand_mw",
}


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _text(node: ET.Element | None) -> str | None:
    if node is None or node.text is None:
        return None
    value = node.text.strip()
    return value or None


def _child(parent: ET.Element, name: str) -> ET.Element | None:
    for child in parent:
        if _local(child.tag) == name:
            return child
    return None


def _children(parent: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in parent if _local(child.tag) == name]


def parse_created_at(raw: str) -> datetime:
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        return value.replace(tzinfo=EST)
    return value.astimezone(timezone.utc).astimezone(EST)


def parse_delivery_date(raw: str) -> date:
    return date.fromisoformat(raw)


def parse_mw(raw: str | None) -> float | None:
    if raw is None or raw == "":
        return None
    return float(raw)


def extract_quantities(hour_or_interval: ET.Element) -> dict[str, float]:
    out: dict[str, float] = {}
    for mq in _children(hour_or_interval, "MQ"):
        name = _text(_child(mq, "MarketQuantity"))
        energy = _text(_child(mq, "EnergyMW"))
        if name is None or energy is None:
            continue
        out[name] = float(energy)
    return out


def quantities_to_columns(quantities: dict[str, float]) -> dict[str, float | None]:
    columns = {column: None for column in set(QUANTITY_COLUMNS.values())}
    for name, value in quantities.items():
        column = QUANTITY_COLUMNS.get(name)
        if column:
            columns[column] = value
    return columns


def forecast_horizon(issue: datetime, target_start: datetime) -> tuple[float, float]:
    """Horizon is target interval start minus forecast issue timestamp."""
    if issue.tzinfo is None:
        issue = issue.replace(tzinfo=EST)
    if target_start.tzinfo is None:
        target_start = target_start.replace(tzinfo=EST)
    delta = target_start - issue
    minutes = delta.total_seconds() / 60.0
    return minutes, minutes / 60.0


def realtime_interval_bounds(market_date: date, hour_ending: int, interval_number: int) -> dict:
    if interval_number < 1 or interval_number > REALTIME_INTERVALS_PER_HOUR:
        # Live files may publish a partial hour; still construct 5-minute slots.
        if interval_number < 1:
            raise ValueError(f"Interval number must be >= 1, got {interval_number}")
    hour = hour_ending_to_intervals(market_date, hour_ending)
    start = hour["interval_start_local"] + timedelta(minutes=(interval_number - 1) * REALTIME_INTERVAL_MINUTES)
    end = start + timedelta(minutes=REALTIME_INTERVAL_MINUTES)
    return {
        "timezone": hour["timezone"],
        "time_convention": hour["time_convention"],
        "interval_start_local": start,
        "interval_end_local": end,
        "interval_start_utc": start.astimezone(timezone.utc),
        "interval_end_utc": end.astimezone(timezone.utc),
    }


@dataclass
class ParsedTotalsReport:
    doc_title: str
    doc_id: str | None
    report_kind: str
    created_at: datetime
    delivery_date: date
    delivery_hour: int | None
    hours: list[dict[str, Any]] = field(default_factory=list)
    intervals: list[dict[str, Any]] = field(default_factory=list)
    schema_ok: bool = True
    warnings: list[str] = field(default_factory=list)


def _report_kind(doc_id: str | None, title: str) -> str:
    blob = f"{doc_id or ''} {title}".lower()
    if "realtime" in blob or "real-time" in blob:
        return "REAL_TIME"
    if "predisp" in blob or "pre-dispatch" in blob or "predispatch" in blob:
        return "PRE_DISPATCH"
    if (doc_id or "").upper() == "DATOTALS" or "day-ahead" in blob:
        return "DAY_AHEAD"
    raise UnexpectedSchemaError(f"Unrecognized IESO Totals report: {doc_id} {title}")


def parse_totals_xml(payload: bytes) -> ParsedTotalsReport:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"Totals XML is not well-formed: {exc}") from exc
    if _local(root.tag) != "Document":
        raise UnexpectedSchemaError(f"Expected Document root, got {_local(root.tag)}")

    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise UnexpectedSchemaError("Totals XML missing DocHeader or DocBody")

    title = _text(_child(header, "DocTitle")) or ""
    created_raw = _text(_child(header, "CreatedAt"))
    delivery_raw = _text(_child(body, "DeliveryDate"))
    if not created_raw or not delivery_raw:
        raise UnexpectedSchemaError("Totals XML missing CreatedAt or DeliveryDate")

    doc_id = root.attrib.get("docID")
    kind = _report_kind(doc_id, title)
    created_at = parse_created_at(created_raw)
    delivery_date = parse_delivery_date(delivery_raw)
    delivery_hour_raw = _text(_child(body, "DeliveryHour"))
    delivery_hour = int(delivery_hour_raw) if delivery_hour_raw else None

    parsed = ParsedTotalsReport(
        doc_title=title,
        doc_id=doc_id,
        report_kind=kind,
        created_at=created_at,
        delivery_date=delivery_date,
        delivery_hour=delivery_hour,
    )

    energies = _child(body, "Energies")
    if energies is None:
        raise UnexpectedSchemaError("Totals XML missing Energies")

    if kind in {"DAY_AHEAD", "PRE_DISPATCH"}:
        hour_tag = "HourlyEnergy" if kind == "DAY_AHEAD" else "HourlyConstrainedEnergy"
        hours = _children(energies, hour_tag)
        if not hours:
            raise UnexpectedSchemaError(f"{kind} report has no {hour_tag} rows")
        for node in hours:
            he_raw = _text(_child(node, "DeliveryHour"))
            if he_raw is None:
                parsed.warnings.append("Hour row missing DeliveryHour")
                continue
            hour_ending = int(he_raw)
            if hour_ending < 1 or hour_ending > 24:
                parsed.warnings.append(f"Invalid DeliveryHour {hour_ending}")
                continue
            quantities = extract_quantities(node)
            columns = quantities_to_columns(quantities)
            intervals = hour_ending_to_intervals(delivery_date, hour_ending)
            parsed.hours.append(
                {
                    "market_date": delivery_date,
                    "hour_ending": hour_ending,
                    "quantities": quantities,
                    **columns,
                    **intervals,
                    "report_created_at": created_at,
                    "source_record_reference": f"{delivery_date.isoformat()} HE{hour_ending:02d}",
                }
            )
        return parsed

    if delivery_hour is None:
        raise UnexpectedSchemaError("Real-time Totals XML missing DeliveryHour")
    intervals = _children(energies, "IntervalEnergy")
    if not intervals:
        raise UnexpectedSchemaError("Real-time Totals report has no IntervalEnergy rows")
    for node in intervals:
        interval_raw = _text(_child(node, "Interval"))
        if interval_raw is None:
            parsed.warnings.append("Interval row missing Interval")
            continue
        interval_number = int(interval_raw)
        quantities = extract_quantities(node)
        columns = quantities_to_columns(quantities)
        bounds = realtime_interval_bounds(delivery_date, delivery_hour, interval_number)
        flag = _text(_child(node, "Flag"))
        parsed.intervals.append(
            {
                "market_date": delivery_date,
                "hour_ending": delivery_hour,
                "interval_number": interval_number,
                "quantities": quantities,
                "flag": flag,
                **columns,
                **bounds,
                "report_created_at": created_at,
                "source_record_reference": (
                    f"{delivery_date.isoformat()} HE{delivery_hour:02d} I{interval_number:02d}"
                ),
            }
        )
    return parsed


def validate_totals_xml(payload: bytes) -> list[str]:
    parsed = parse_totals_xml(payload)
    errors: list[str] = []
    if parsed.report_kind in {"DAY_AHEAD", "PRE_DISPATCH"}:
        hours = {row["hour_ending"] for row in parsed.hours}
        if not hours:
            errors.append("No hourly rows parsed")
        if any("Total Load" not in row["quantities"] for row in parsed.hours):
            errors.append("Total Load missing from one or more hours")
    else:
        if not parsed.intervals:
            errors.append("No real-time intervals parsed")
        if parsed.delivery_hour is None:
            errors.append("DeliveryHour missing")
    return errors
