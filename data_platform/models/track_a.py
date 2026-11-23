"""Increment 03.3 Track A physical tables: Adequacy vintages, FSA, industrial load."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base


class StandardizedIesoAdequacyHourly(Base):
    """Source-specific Adequacy hour. One row per report version × delivery hour."""

    __tablename__ = "std_ieso_adequacy_hourly"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "delivery_date",
            "hour_ending",
            name="uq_std_ieso_adequacy_hourly_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    forecast_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    forecast_lead_hours: Mapped[float | None] = mapped_column(Float)
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    forecast_ontario_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_average_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_peak_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_peak_applicability: Mapped[str] = mapped_column(String(40), nullable=False, default="UNKNOWN")
    wind_embedded_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    solar_embedded_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_total_supply_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_total_requirement_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_capacity_excess_shortfall_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_energy_capacity_excess_shortfall_mwh: Mapped[float | None] = mapped_column(Numeric(14, 3))
    qa_capacity_excess_shortfall_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    qa_capacity_excess_shortfall_variance_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedDemandForecastHourlyVintage(Base):
    """C01 forecast physical asset: Adequacy vintage × delivery hour. Never overwrite vintages."""

    __tablename__ = "cur_demand_forecast_hourly_vintage"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "delivery_date",
            "hour_ending",
            name="uq_cur_demand_forecast_hourly_vintage_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    geography_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    forecast_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    forecast_lead_hours: Mapped[float | None] = mapped_column(Float)
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    forecast_ontario_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_average_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_peak_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_peak_applicability: Mapped[str] = mapped_column(String(40), nullable=False, default="UNKNOWN")
    wind_embedded_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    solar_embedded_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_total_supply_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_total_requirement_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_capacity_excess_shortfall_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    forecast_energy_capacity_excess_shortfall_mwh: Mapped[float | None] = mapped_column(Numeric(14, 3))
    qa_capacity_excess_shortfall_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    qa_capacity_excess_shortfall_variance_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    vintage_sequence: Mapped[int | None] = mapped_column(Integer)
    is_first_vintage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_latest_vintage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_last_pre_delivery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    previous_average_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    first_average_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    latest_average_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    last_pre_delivery_average_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    previous_peak_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    first_peak_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    latest_peak_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    last_pre_delivery_peak_forecast_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoFsaHourly(Base):
    """Source-specific FSA consumption hour. Grain matches the publisher CSV."""

    __tablename__ = "std_ieso_fsa_hourly"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "consumption_date",
            "hour_ending",
            "geographic_area_code",
            "customer_type",
            "price_plan",
            name="uq_std_ieso_fsa_hourly_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    consumption_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    geographic_area_code: Mapped[str] = mapped_column(String(16), nullable=False)
    geographic_precision: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_type: Mapped[str] = mapped_column(String(80), nullable=False)
    price_plan: Mapped[str] = mapped_column(String(80), nullable=False)
    total_consumption_kwh: Mapped[float | None] = mapped_column(Numeric(18, 6))
    premise_count: Mapped[int | None] = mapped_column(Integer)
    source_value_status: Mapped[str] = mapped_column(String(40), nullable=False, default="OBSERVED")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_period: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedFsaSmallCustomerHourly(Base):
    """Supporting canonical asset for Product 5. Not C10."""

    __tablename__ = "cur_fsa_small_customer_consumption_hourly"
    __table_args__ = (
        UniqueConstraint(
            "consumption_date",
            "hour_ending",
            "geographic_area_code",
            "customer_type",
            "price_plan",
            name="uq_cur_fsa_small_customer_hourly_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    consumption_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    geographic_area_code: Mapped[str] = mapped_column(String(16), nullable=False)
    geographic_precision: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_type: Mapped[str] = mapped_column(String(80), nullable=False)
    price_plan: Mapped[str] = mapped_column(String(80), nullable=False)
    total_consumption_kwh: Mapped[float | None] = mapped_column(Numeric(18, 6))
    premise_count: Mapped[int | None] = mapped_column(Integer)
    fsa_consumption_mwh: Mapped[float | None] = mapped_column(Numeric(18, 6))
    source_value_status: Mapped[str] = mapped_column(String(40), nullable=False, default="OBSERVED")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_period: Mapped[str | None] = mapped_column(String(40))
    source_lag_days: Mapped[int | None] = mapped_column(Integer)
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoIndustrialHourly(Base):
    """Industrial source grain: report month × delivery date × hour × sector quantity."""

    __tablename__ = "std_ieso_industrial_hourly"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "delivery_date",
            "hour_ending",
            "sector_id",
            name="uq_std_ieso_industrial_hourly_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    report_month: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    sector_id: Mapped[str] = mapped_column(String(40), nullable=False)
    sector_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_field: Mapped[str] = mapped_column(String(40), nullable=False)
    aggregation_role: Mapped[str] = mapped_column(String(40), nullable=False)
    reported_load_mwh: Mapped[float | None] = mapped_column(Numeric(14, 3))
    population_scope: Mapped[str] = mapped_column(Text, nullable=False)
    naics_context: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedIndustrialLoadSectorMonthly(Base):
    """Supporting canonical asset for Product 6. Not C10/C11. Monthly native grain."""

    __tablename__ = "cur_industrial_load_sector_monthly"
    __table_args__ = (UniqueConstraint("year_month", "sector_id", name="uq_cur_industrial_load_sector_monthly_grain"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    year_month: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    sector_id: Mapped[str] = mapped_column(String(40), nullable=False)
    sector_name: Mapped[str] = mapped_column(String(160), nullable=False)
    aggregation_role: Mapped[str] = mapped_column(String(40), nullable=False)
    reported_load_mwh: Mapped[float | None] = mapped_column(Numeric(16, 3))
    population_scope: Mapped[str] = mapped_column(Text, nullable=False)
    naics_context: Mapped[str] = mapped_column(Text, nullable=False)
    sector_share_pct: Mapped[float | None] = mapped_column(Numeric(8, 4))
    sector_mom_growth_pct: Mapped[float | None] = mapped_column(Numeric(10, 4))
    ontario_demand_mwh: Mapped[float | None] = mapped_column(Numeric(16, 3))
    ontario_demand_completeness: Mapped[str | None] = mapped_column(String(40))
    ontario_demand_mom_growth_pct: Mapped[float | None] = mapped_column(Numeric(10, 4))
    relative_growth_differential_pct: Mapped[float | None] = mapped_column(Numeric(10, 4))
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TrackABackfillProgress(Base):
    """Observable progress for large Track A backfills (especially FSA)."""

    __tablename__ = "ops_track_a_backfill_progress"
    __table_args__ = (UniqueConstraint("adapter_key", name="uq_ops_track_a_backfill_adapter"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    adapter_key: Mapped[str] = mapped_column(String(80), nullable=False)
    files_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_downloaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_known: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_parsed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_parsed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_standardized: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_published: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    earliest_period: Mapped[str | None] = mapped_column(String(40))
    latest_period: Mapped[str | None] = mapped_column(String(40))
    remaining_periods: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    extra: Mapped[str | None] = mapped_column(Text)
