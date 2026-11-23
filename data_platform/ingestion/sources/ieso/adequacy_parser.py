"""Parse IESO Adequacy3 XML after live schema verification (Aug 2026).

Verified publisher paths (http://www.ieso.ca/schema):

  DocHeader/CreatedAt
  DocBody/DeliveryDate
  ForecastDemand/OntarioDemand/ForecastOntDemand/Demand/EnergyMW
  ForecastDemand/OntarioDemand/AverageDemand/Demand/EnergyMW
  ForecastDemand/OntarioDemand/PeakDemand/Demand/EnergyMW   (blank after lead day 10)
  ForecastDemand/OntarioDemand/WindEmbedded/Embedded/EnergyMW
  ForecastDemand/OntarioDemand/SolarEmbedded/Embedded/EnergyMW
  ForecastSupply/TotalSupplies/Supply/EnergyMW
  ForecastDemand/TotalRequirements/Requirement/EnergyMW
  ForecastDemand/ExcessCapacities/Capacity/EnergyMW
  ForecastDemand/ExcessEnergies/Energy/EnergyMWhr

Peak Demand is published for delivery dates 0–10 days after CreatedAt date.
Lead day 11–34 Peak EnergyMW is empty. That is EXPECTED_PARTIAL, not MISSING.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from data_platform.exceptions import InvalidSourceContentError
from data_platform.ingestion.sources.ieso.time_model import EST, hour_ending_to_intervals
from data_platform.ingestion.sources.ieso.totals_parser import (
    _child,
    _children,
    _local,
    _text,
    parse_created_at,
    parse_delivery_date,
    parse_mw,
)
from data_platform.ingestion.sources.ieso.totals_parser import forecast_horizon

import xml.etree.ElementTree as ET

PEAK_MAX_LEAD_DAYS = 10
FORMULA_VERSION = "1.0.0"

HOUR_SERIES = {
    "forecast_ontario_demand_mw": ("ForecastDemand", "OntarioDemand", "ForecastOntDemand", "Demand", "EnergyMW"),
    "forecast_average_demand_mw": ("ForecastDemand", "OntarioDemand", "AverageDemand", "Demand", "EnergyMW"),
    "forecast_peak_demand_mw": ("ForecastDemand", "OntarioDemand", "PeakDemand", "Demand", "EnergyMW"),
    "wind_embedded_forecast_mw": ("ForecastDemand", "OntarioDemand", "WindEmbedded", "Embedded", "EnergyMW"),
    "solar_embedded_forecast_mw": ("ForecastDemand", "OntarioDemand", "SolarEmbedded", "Embedded", "EnergyMW"),
    "forecast_total_supply_mw": ("ForecastSupply", "TotalSupplies", "Supply", "EnergyMW"),
    "forecast_total_requirement_mw": ("ForecastDemand", "TotalRequirements", "Requirement", "EnergyMW"),
    "forecast_capacity_excess_shortfall_mw": ("ForecastDemand", "ExcessCapacities", "Capacity", "EnergyMW"),
    "forecast_energy_capacity_excess_shortfall_mwh": ("ForecastDemand", "ExcessEnergies", "Energy", "EnergyMWhr"),
}

SOURCE_FIELD_NAMES = {
    "forecast_ontario_demand_mw": "ForecastOntDemand/Demand/EnergyMW",
    "forecast_average_demand_mw": "AverageDemand/Demand/EnergyMW",
    "forecast_peak_demand_mw": "PeakDemand/Demand/EnergyMW",
    "wind_embedded_forecast_mw": "WindEmbedded/Embedded/EnergyMW",
    "solar_embedded_forecast_mw": "SolarEmbedded/Embedded/EnergyMW",
    "forecast_total_supply_mw": "TotalSupplies/Supply/EnergyMW",
    "forecast_total_requirement_mw": "TotalRequirements/Requirement/EnergyMW",
    "forecast_capacity_excess_shortfall_mw": "ExcessCapacities/Capacity/EnergyMW",
    "forecast_energy_capacity_excess_shortfall_mwh": "ExcessEnergies/Energy/EnergyMWhr",
}


@dataclass
class ParsedAdequacyReport:
    created_at: datetime
    delivery_date: date
    doc_title: str | None
    hours: list[dict] = field(default_factory=list)


def _descend(root: ET.Element, *names: str) -> ET.Element | None:
    node: ET.Element | None = root
    for name in names:
        if node is None:
            return None
        node = _child(node, name)
    return node


def _hour_map(container: ET.Element | None, row_tag: str, value_tag: str) -> dict[int, str | None]:
    out: dict[int, str | None] = {}
    if container is None:
        return out
    for row in _children(container, row_tag):
        hour_raw = _text(_child(row, "DeliveryHour"))
        if hour_raw is None:
            continue
        hour = int(hour_raw)
        value_node = _child(row, value_tag)
        if value_node is None:
            out[hour] = None
        else:
            out[hour] = _text(value_node)
    return out


def peak_applicability(
    *,
    created_at: datetime,
    delivery_date: date,
    raw_value: str | None,
    peak_section_present: bool,
) -> str:
    if not peak_section_present:
        return "SOURCE_MISSING"
    created_date = created_at.date() if hasattr(created_at, "date") else created_at
    lead_days = (delivery_date - created_date).days
    has_value = raw_value is not None and raw_value != ""
    if has_value:
        return "AVAILABLE"
    if lead_days > PEAK_MAX_LEAD_DAYS:
        return "OUTSIDE_PUBLISHER_HORIZON"
    if raw_value == "":
        return "SOURCE_BLANK"
    if raw_value is None:
        return "SOURCE_MISSING"
    return "UNKNOWN"


def parse_adequacy_xml(payload: bytes) -> ParsedAdequacyReport:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidSourceContentError(f"Adequacy XML is not well formed: {exc}") from exc
    if _local(root.tag) != "Document":
        raise InvalidSourceContentError(f"Expected Adequacy Document root, got {_local(root.tag)}")
    header = _child(root, "DocHeader")
    body = _child(root, "DocBody")
    if header is None or body is None:
        raise InvalidSourceContentError("Adequacy XML missing DocHeader or DocBody")
    created_raw = _text(_child(header, "CreatedAt"))
    delivery_raw = _text(_child(body, "DeliveryDate"))
    if created_raw is None or delivery_raw is None:
        raise InvalidSourceContentError("Adequacy XML missing CreatedAt or DeliveryDate")
    created_at = parse_created_at(created_raw)
    delivery_date = parse_delivery_date(delivery_raw)
    title = _text(_child(header, "DocTitle"))

    series: dict[str, dict[int, str | None]] = {}
    peak_present = _descend(body, "ForecastDemand", "OntarioDemand", "PeakDemand") is not None
    for field_name, path in HOUR_SERIES.items():
        *parents, row_tag, value_tag = path
        container = _descend(body, *parents)
        series[field_name] = _hour_map(container, row_tag, value_tag)

    hours: list[dict] = []
    hour_ids = sorted({hour for values in series.values() for hour in values})
    for hour_ending in hour_ids:
        bounds = hour_ending_to_intervals(delivery_date, hour_ending)
        horizon_minutes, horizon_hours = forecast_horizon(created_at, bounds["interval_start_local"])
        peak_raw = series["forecast_peak_demand_mw"].get(hour_ending)
        applicability = peak_applicability(
            created_at=created_at,
            delivery_date=delivery_date,
            raw_value=peak_raw,
            peak_section_present=peak_present,
        )
        peak_mw = parse_mw(peak_raw) if applicability == "AVAILABLE" else None
        row = {
            "delivery_date": delivery_date,
            "hour_ending": hour_ending,
            "forecast_created_at": created_at,
            "forecast_lead_hours": horizon_hours,
            "forecast_lead_minutes": horizon_minutes,
            "interval_start_local": bounds["interval_start_local"],
            "interval_end_local": bounds["interval_end_local"],
            "forecast_ontario_demand_mw": parse_mw(series["forecast_ontario_demand_mw"].get(hour_ending)),
            "forecast_average_demand_mw": parse_mw(series["forecast_average_demand_mw"].get(hour_ending)),
            "forecast_peak_demand_mw": peak_mw,
            "forecast_peak_applicability": applicability,
            "wind_embedded_forecast_mw": parse_mw(series["wind_embedded_forecast_mw"].get(hour_ending)),
            "solar_embedded_forecast_mw": parse_mw(series["solar_embedded_forecast_mw"].get(hour_ending)),
            "forecast_total_supply_mw": parse_mw(series["forecast_total_supply_mw"].get(hour_ending)),
            "forecast_total_requirement_mw": parse_mw(series["forecast_total_requirement_mw"].get(hour_ending)),
            "forecast_capacity_excess_shortfall_mw": parse_mw(
                series["forecast_capacity_excess_shortfall_mw"].get(hour_ending)
            ),
            "forecast_energy_capacity_excess_shortfall_mwh": parse_mw(
                series["forecast_energy_capacity_excess_shortfall_mwh"].get(hour_ending)
            ),
            "quality_status": "validated",
        }
        supply = row["forecast_total_supply_mw"]
        requirement = row["forecast_total_requirement_mw"]
        if supply is not None and requirement is not None:
            row["qa_capacity_excess_shortfall_mw"] = supply - requirement
            published = row["forecast_capacity_excess_shortfall_mw"]
            row["qa_capacity_excess_shortfall_variance_mw"] = (
                None if published is None else row["qa_capacity_excess_shortfall_mw"] - published
            )
        else:
            row["qa_capacity_excess_shortfall_mw"] = None
            row["qa_capacity_excess_shortfall_variance_mw"] = None
        if applicability == "OUTSIDE_PUBLISHER_HORIZON":
            row["quality_status"] = "expected_partial"
        hours.append(row)
    return ParsedAdequacyReport(
        created_at=created_at,
        delivery_date=delivery_date,
        doc_title=title,
        hours=hours,
    )


def demand_forecast_error_mw(actual: float, forecast: float) -> float:
    """Product 1/2 sign: actual − forecast. Distinct from DA/PD Total Load signed_error_mw."""
    return float(actual) - float(forecast)


def absolute_demand_forecast_error_mw(actual: float, forecast: float) -> float:
    return abs(demand_forecast_error_mw(actual, forecast))


def ape_pct(actual: float, error_mw: float) -> float | None:
    if actual == 0:
        return None
    return abs(float(error_mw)) / float(actual) * 100.0
