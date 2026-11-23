from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class Pagination(BaseModel):
    limit: int
    offset: int
    returned: int
    total: int | None = None


class Envelope(BaseModel):
    product: str
    product_slug: str
    product_version: str
    source: str
    retrieved_at: datetime
    quality_status: str
    grain: str
    frequency: str
    pagination: Pagination | None = None
    data: list[Any]
    access_tier: str | None = None
    available_history_start: date | None = None
    entitled_history_start: date | None = None
    requested_start: date | None = None
    requested_end: date | None = None


class HourlyDemandRow(BaseModel):
    observation_id: str
    market_date: date
    hour_ending: int
    interval_start_local: datetime
    interval_end_local: datetime
    interval_start_utc: datetime
    interval_end_utc: datetime
    timezone: str
    ontario_demand_mw: float
    market_demand_mw: float
    quality_status: str
    source_record_reference: str
    data_product_version: str


class DailyDemandRow(BaseModel):
    market_date: date
    hour_count: int
    ontario_demand_avg_mw: float
    ontario_demand_peak_mw: float
    ontario_demand_min_mw: float
    ontario_energy_mwh: float
    ontario_peak_hour_ending: int
    ontario_load_factor: float | None = None
    market_demand_avg_mw: float
    market_demand_peak_mw: float
    market_demand_min_mw: float
    market_energy_mwh: float


class MonthlyDemandRow(BaseModel):
    year: int
    month: int
    hour_count: int
    ontario_demand_avg_mw: float
    ontario_demand_peak_mw: float
    ontario_demand_min_mw: float
    ontario_energy_mwh: float
    ontario_peak_yoy_change_mw: float | None = None
    ontario_avg_yoy_change_mw: float | None = None
    ontario_load_factor: float | None = None


class AnnualDemandRow(BaseModel):
    year: int
    hour_count: int
    ontario_demand_avg_mw: float
    ontario_demand_peak_mw: float
    ontario_demand_min_mw: float
    ontario_energy_mwh: float
    ontario_peak_yoy_change_mw: float | None = None
    ontario_avg_yoy_change_mw: float | None = None
    ontario_avg_yoy_change_pct: float | None = None


class ProductSummary(BaseModel):
    slug: str
    name: str
    domain: str
    jurisdiction: str
    owner: str
    product_status: str
    version: str
    update_frequency: str
    freshness_target: str
    access_tier: str
    grain: str
    description: str
    source_count: int
    last_refreshed_at: datetime | None = None
    historical_start: date | None = None
    historical_end: date | None = None
    quality_status: str | None = None
    publisher_name: str | None = None
    composition_status: str | None = None
    product_health: str | None = None
    completeness_state: str | None = None
    quality_origin: str | None = None
    source_health: str | None = None
    pipeline_health: str | None = None
    product_maturity: str | None = None
    product_coverage: str | None = None
    current_release_scope: str | None = None
    product_family: str | None = None


class QualityItem(BaseModel):
    rule_id: str
    rule_name: str
    dimension: str
    severity: str
    result: str
    message: str
    threshold: str | None
    executed_at: datetime


class LineageNode(BaseModel):
    type: str
    id: str
    label: str


class LineageEdgeOut(BaseModel):
    from_id: str
    to_id: str
    relationship: str


class LineageResponse(BaseModel):
    product: str
    product_version: str
    narrative: str
    nodes: list[LineageNode]
    edges: list[LineageEdgeOut]
    latest_ingestion_id: str | None = None
    latest_ingestion_status: str | None = None
    latest_content_hash: str | None = None
