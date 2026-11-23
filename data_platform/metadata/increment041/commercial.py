"""Commercial catalogue semantics for Patch 04.1.

commercial_visible != data_available != api_available != download_available
"""

from __future__ import annotations

ONTARIO_DEMAND_SLUG = "energy.ontario.electricity_demand"
DISTRIBUTOR_INTELLIGENCE_SLUG = "energy.ontario.electricity_distributor_intelligence"

INTERNAL_CANONICAL_SLUGS = (
    "demand_forecast_actual_hourly",
    "generation_facility_hourly",
    "generation_fuel_hourly",
    "variable_generation_forecast_hourly",
    "energy_price_location_interval",
    "constraint_market_interval",
    "operating_reserve_interval",
    "intertie_market_interval",
    "transmission_capacity_outage",
)

FAMILY_ORDER = (
    "Ontario Demand & Adequacy",
    "Generation & Renewables",
    "Market Prices & Congestion",
    "Operating Reserve",
    "Interties & Transmission",
    "Ontario Electricity Distributor Intelligence",
)

CUSTOMER_USES = {
    "Ontario Demand & Adequacy": ("Forecasting", "Market Analytics"),
    "Generation & Renewables": ("Generation", "Forecasting"),
    "Market Prices & Congestion": ("Trading", "Market Analytics"),
    "Operating Reserve": ("Trading", "Market Analytics"),
    "Interties & Transmission": ("Transmission", "Trading"),
    "Ontario Electricity Distributor Intelligence": ("Distribution", "Regulatory Analytics"),
}

INTENDED_USERS = {
    "Ontario Demand & Adequacy": (
        "System planners, demand analysts, load-serving researchers, and applications that need governed Ontario demand context."
    ),
    "Generation & Renewables": (
        "Generation analysts, renewable-desk researchers, and market monitors."
    ),
    "Market Prices & Congestion": (
        "Traders, congestion analysts, and market-design researchers."
    ),
    "Operating Reserve": (
        "Reserve analysts, operators, and settlement-context researchers."
    ),
    "Interties & Transmission": (
        "Intertie traders, transmission analysts, and rights-market researchers."
    ),
    "Ontario Electricity Distributor Intelligence": (
        "Distributor analysts, regulators, and researchers using public OEB RRR."
    ),
}

LIFECYCLE_BADGE = {
    "LIVE": "Live",
    "BETA": "Beta",
    "VALIDATING": "Validating",
    "DATA_BUILDING": "In Development",
    "DATA_CONTRACTED": "Data Contracted",
    "DISCOVERY": "Coming Soon",
    "DEPRECATED": "Deprecated",
}

CUSTOMER_PROBLEMS = {
    1: "Need a governed comparison of Adequacy average-demand forecasts against realized hourly Ontario Demand.",
    2: "Need a governed comparison of Adequacy peak-demand forecasts against realized hourly Ontario Demand peaks.",
    3: "Need to track how Adequacy demand forecasts revise across vintages before delivery.",
    4: "Need Adequacy forecast Ontario Demand set next to realized RT demand conditions without substituting Total Load.",
    5: "Need FSA-level intelligence for residential and GS <50 kW consumption, without treating it as system Ontario Demand.",
    6: "Need reported industrial electricity activity by sector, without summing it into total directly connected load.",
    7: "Need dispatchable generator headroom (capability minus output) with wind/solar excluded from that definition.",
    8: "Need dispatchable utilization in locational or zonal price context without causal price-output claims.",
    9: "Need reported fuel mix versus Ontario Demand with explicit population qualification.",
    10: "Need each fuel's contribution to reported provincial generation output.",
    11: "Need facility-level wind and solar forecast performance against realized output.",
    12: "Need provincial variable-generation forecasts set against Ontario Demand coverage.",
    13: "Need SBG export-relief performance without inventing unconstrained surplus.",
    14: "Need SBG observations in market-price context without causal surplus-to-price claims.",
    15: "Need DA versus RT Ontario zonal price convergence as a descriptive market product.",
    16: "Need PD versus RT Ontario zonal price convergence as a descriptive market product.",
    17: "Need locational DA versus RT LMP convergence without treating it as a settlement statement.",
    18: "Need locational basis to the Ontario zonal price with explicit location qualification.",
    19: "Need day-ahead constraint and LMP dispersion as published market conditions.",
    20: "Need real-time constraint and price dispersion as published market conditions.",
    21: "Need global market power condition price context without alleging market-power findings.",
    22: "Need virtual-transaction market activity as a governed descriptive product.",
    23: "Need LFDA observations in price-deviation context without reconstructing settlement.",
    24: "Need operating-reserve shortfall horizon context from published IESO measures.",
    25: "Need operating-reserve activation and price context without fabricating activations.",
    26: "Need DA–PD–RT operating-reserve price convergence as a descriptive product.",
    27: "Need intertie schedule, flow, and limit utilization with verified sign conventions.",
    28: "Need transmission outage capacity impact from published limit vintages.",
    29: "Need transmission-rights auction and congestion-value context without participant CT104 bills.",
    30: "Need system-level transmission peak and network-charge context without customer CT650 bills.",
    31: "Need a governed reference dataset of Ontario electricity distributors, historical names, and successors.",
    32: "Need governed distributor customer and connection counts without treating customers as connections.",
    33: "Need governed distributor consumption and demand in native OEB units, not IESO Ontario Demand.",
    34: "Need governed distributor reliability indicators without equating them to IESO system reliability.",
    35: "Need governed distributor service-quality percentages without a composite score.",
    36: "Need interruption-cause composition as OEB publishes it, without inferred root-cause claims.",
    37: "Need peer context for distributor measures without a composite utility score.",
}

ONTARIO_DEMAND_COPY = {
    "slug": ONTARIO_DEMAND_SLUG,
    "name": "Ontario Electricity Demand",
    "description": (
        "Hourly Ontario and market electricity demand, published as a governed Ask Bhalo data product."
    ),
    "customer_problem": (
        "Need a governed hourly series of Ontario and market electricity demand that analysts "
        "and applications can reuse without reconstructing IESO reports."
    ),
    "intended_users": (
        "Analysts, data scientists, and applications that need governed hourly Ontario and market demand."
    ),
    "catalogue_family": "Ontario Demand & Adequacy",
    "grain": "one row per Ontario market date and hour-ending",
    "published_measures": ["ontario_electricity_demand", "market_demand"],
    "ieso_equation_relationships": [],
    "derived_measures": [],
    "modelled_measures": [],
    "known_limitations": (
        "Hour-ending Ontario Demand and Market Demand only. IESO Total Load is not Ontario Demand "
        "and is not used as a forecast-error pair in this product."
    ),
}


def catalogue_family_for_code(product_code: int) -> str:
    if product_code <= 6:
        return "Ontario Demand & Adequacy"
    if product_code <= 14:
        return "Generation & Renewables"
    if product_code <= 22:
        return "Market Prices & Congestion"
    if product_code <= 26:
        return "Operating Reserve"
    if product_code <= 30:
        return "Interties & Transmission"
    return "Ontario Electricity Distributor Intelligence"


def delivery_status_for(status: str) -> str:
    if status == "BLOCKED":
        return "WAITING_ON_SOURCE"
    return "ON_TRACK"


def methodology_note(reproducibility: str | None) -> str:
    value = reproducibility or ""
    if "PARTIALLY" in value:
        return (
            "Some measures are published by IESO; others are calculated deterministically by Ask Bhalo. "
            "This product does not reproduce participant settlement statements."
        )
    if "WITH_TRANSFORMATION" in value:
        return (
            "Published IESO values are transformed to this product’s grain and compared under Ask Bhalo definitions."
        )
    return "Measures follow published IESO definitions as transformed and governed by Ask Bhalo."


def related_codes_for(product_code: int) -> list[int]:
    special = {
        27: [28, 29],
        28: [27, 29],
        29: [27, 28, 30],
        30: [28, 29],
        31: [32, 37],
        32: [31, 33, 37],
        33: [32, 31, 37],
        34: [36, 35, 37],
        35: [34, 37],
        36: [34, 37],
        37: [31, 32, 33, 34],
    }
    if product_code in special:
        return special[product_code]
    family = [
        code
        for code in range(1, 38)
        if catalogue_family_for_code(code) == catalogue_family_for_code(product_code) and code != product_code
    ]
    nearby = [code for code in family if abs(code - product_code) <= 2]
    return nearby[:4]


def commercial_readiness(*, data_available: bool, api_available: bool, delivery_status: str, lifecycle: str) -> str:
    if data_available and api_available:
        return "READY"
    if delivery_status in {"WAITING_ON_SOURCE", "BLOCKED"}:
        return "BLOCKED"
    if lifecycle == "DATA_CONTRACTED":
        return "DATA_CONTRACTED"
    if lifecycle == "DATA_BUILDING":
        return "IN_DEVELOPMENT"
    if lifecycle == "VALIDATING":
        return "VALIDATING"
    return "NOT_READY"


def status_badge(lifecycle: str, data_available: bool) -> str:
    if lifecycle == "DEPRECATED":
        return LIFECYCLE_BADGE[lifecycle]
    if lifecycle in LIFECYCLE_BADGE:
        return LIFECYCLE_BADGE[lifecycle]
    if not data_available:
        return "Coming Soon"
    return lifecycle.replace("_", " ").title()


def split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def activate_consumer_spec(row: dict) -> None:
    """Mark a 03.2 consumer product as commercially visible without implying live data."""
    family = catalogue_family_for_code(int(row["product_code"]))
    row["catalogue_family"] = family
    row["lifecycle"] = "DATA_CONTRACTED"
    row["delivery_status"] = delivery_status_for(str(row.get("status") or ""))
    row["commercial_visible"] = True
    row["data_available"] = False
    row["api_available"] = False
    row["download_available"] = False
    row["commercial_exposed"] = True
    row["customer_problem"] = CUSTOMER_PROBLEMS[int(row["product_code"])]
    row["intended_users"] = INTENDED_USERS[family]
    row["product_family"] = row.get("product_family") or "ontario-ieso-market-intelligence"
    row["methodology_version"] = row.get("methodology_version") or "0.1.0"
    row["quality_status"] = row.get("quality_status") or "unvalidated"
