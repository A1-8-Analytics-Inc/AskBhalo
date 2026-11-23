"""Increment 03 forecast, report-version, capture, comparability, and entitlement models."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base, TimestampMixin


class SourceReportVersion(Base):
    """One publisher artifact/version. Never collapsed with a later file for the same trade date."""

    __tablename__ = "src_report_versions"
    __table_args__ = (
        UniqueConstraint(
            "source_dataset_id",
            "source_file_name",
            "content_hash",
            name="uq_src_report_version_artifact",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    source_ingestion_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id")
    )
    capture_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_capture_runs.id")
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id")
    )
    source_file_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_url: Mapped[str | None] = mapped_column(String(1000))
    filename_stem: Mapped[str | None] = mapped_column(String(255), index=True)
    source_report_date: Mapped[date | None] = mapped_column(Date, index=True)
    filename_hour_ending: Mapped[int | None] = mapped_column(Integer)
    report_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    publisher_version: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    supersedes_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id")
    )
    is_latest_known_version: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version_relationship: Mapped[str] = mapped_column(String(40), nullable=False, default="FORECAST_RUN")
    artifact_kind: Mapped[str] = mapped_column(String(40), nullable=False, default="DATED")
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_publicly_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    no_longer_in_public_window_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CaptureRun(Base):
    """Operational record for one ephemeral capture attempt (listing + retrieve + ingest)."""

    __tablename__ = "ops_capture_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    adapter_key: Mapped[str] = mapped_column(String(80), nullable=False)
    mode: Mapped[str] = mapped_column(String(40), nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="started")
    source_frontier: Mapped[str | None] = mapped_column(String(80))
    files_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    known_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    changed_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    versions_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_artifacts_stored: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ingest_success: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ingest_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_result: Mapped[str | None] = mapped_column(String(40))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    failure_message: Mapped[str | None] = mapped_column(Text)
    extra: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MetricComparability(TimestampMixin, Base):
    """Governed relationship between a forecast metric and an actual metric."""

    __tablename__ = "sem_metric_comparability"
    __table_args__ = (
        UniqueConstraint("forecast_metric_id", "actual_metric_id", name="uq_sem_metric_comparability"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    forecast_metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False
    )
    actual_metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False
    )
    comparability_status: Mapped[str] = mapped_column(String(40), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    transformation_id: Mapped[str | None] = mapped_column(
        String(80), ForeignKey("lin_transformations.id")
    )
    transformation_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_authority: Mapped[str | None] = mapped_column(String(160))
    validated_by: Mapped[str | None] = mapped_column(String(160))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StandardizedIesoTotalsHourly(Base):
    """Source-specific DA/PD totals hour. Not a consumer contract."""

    __tablename__ = "std_ieso_totals_hourly"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "market_date",
            "hour_ending",
            name="uq_std_ieso_totals_hourly_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    report_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    report_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_energy_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_loss_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_load_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    dispatchable_load_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_10s_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_10n_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_30r_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    quantities: Mapped[dict | None] = mapped_column(JSONB)
    source_record_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoRealtimeInterval(Base):
    """Source-specific Real-time Totals 5-minute interval. Not a consumer contract."""

    __tablename__ = "std_ieso_realtime_interval"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "interval_number",
            name="uq_std_ieso_realtime_interval_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_number: Mapped[int] = mapped_column(Integer, nullable=False)
    report_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ontario_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_energy_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_loss_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_load_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    dispatchable_load_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_10s_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_10n_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_30r_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    flag: Mapped[str | None] = mapped_column(String(40))
    quantities: Mapped[dict | None] = mapped_column(JSONB)
    source_record_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedForecastObservation(Base):
    """Canonical forecast grain: report version/run × target market hour × metric."""

    __tablename__ = "cur_forecast_observations"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "metric_id",
            "target_market_date",
            "target_hour_ending",
            name="uq_cur_forecast_obs_grain",
        ),
    )

    forecast_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )
    metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False, index=True
    )
    forecast_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    forecast_issue_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    target_market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    target_hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    target_interval_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    target_interval_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    forecast_horizon_minutes: Mapped[float] = mapped_column(Float, nullable=False)
    forecast_horizon_hours: Mapped[float] = mapped_column(Float, nullable=False)
    forecast_value: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False, default="MW")
    quality_status: Mapped[str] = mapped_column(String(32), nullable=False)
    data_product_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedRealtimeInterval(Base):
    """Curated Real-time Totals grain: report version × 5-minute interval. Distinct from hourly actuals."""

    __tablename__ = "cur_energy_realtime_interval"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "interval_number",
            name="uq_cur_realtime_interval_grain",
        ),
    )

    observation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_number: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_start_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(32), nullable=False)
    ontario_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_load_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_energy_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    total_loss_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    flag: Mapped[str | None] = mapped_column(String(40))
    quality_status: Mapped[str] = mapped_column(String(32), nullable=False)
    data_product_version: Mapped[str] = mapped_column(String(32), nullable=False)
    is_latest_known_version: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedDemandActualHourly(Base):
    """C01 actuals grain: one delivery hour of RT Ontario Demand, not repeated per forecast vintage."""

    __tablename__ = "cur_demand_actual_hourly"
    __table_args__ = (
        UniqueConstraint("market_date", "hour_ending", name="uq_cur_demand_actual_hourly_grain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_average_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    actual_peak_demand_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    ontario_demand_mwh: Mapped[float | None] = mapped_column(Numeric(14, 3))
    actual_interval_count: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_interval_count: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    actual_completeness_status: Mapped[str] = mapped_column(String(40), nullable=False)
    aggregation_status: Mapped[str] = mapped_column(String(40), nullable=False)
    quality_status: Mapped[str] = mapped_column(String(32), nullable=False)
    publishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_dataset_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ForecastActualAlignment(Base):
    """Canonical join of a forecast observation to the matching hourly actual, when present."""

    __tablename__ = "cur_forecast_actual_alignment"
    __table_args__ = (
        UniqueConstraint("forecast_id", name="uq_cur_forecast_alignment_forecast"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    forecast_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cur_forecast_observations.forecast_id"), nullable=False
    )
    actual_observation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cur_energy_electricity_demand_hourly.observation_id")
    )
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )
    target_market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    target_hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    time_convention: Mapped[str] = mapped_column(String(40), nullable=False)
    forecast_metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False
    )
    actual_metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False
    )
    comparability_status: Mapped[str] = mapped_column(String(40), nullable=False)
    forecast_value: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    actual_value: Mapped[float | None] = mapped_column(Numeric(12, 3))
    signed_error_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    absolute_error_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    error_publishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProductEntitlement(TimestampMixin, Base):
    """Commercial access window for a data product. Does not delete internal history."""

    __tablename__ = "prd_entitlements"
    __table_args__ = (UniqueConstraint("tier", "product_slug", name="uq_prd_entitlement_tier_product"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tier: Mapped[str] = mapped_column(String(40), nullable=False)
    product_slug: Mapped[str] = mapped_column(String(160), nullable=False)
    history_years: Mapped[int] = mapped_column(Integer, nullable=False)
    api_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    download_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    analytics_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
