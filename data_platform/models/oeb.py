"""Increment 05 OEB Wave 1 physical tables."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base, TimestampMixin


class StandardizedOebRrrObservation(Base):
    """Native OEB RRR observation. One source field value per row."""

    __tablename__ = "std_oeb_rrr_observation"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "current_company_name",
            "historical_company_name",
            "reporting_year",
            "rate_class_source",
            "customer_or_connections",
            "cause_of_interruption",
            "source_field_name",
            name="uq_std_oeb_rrr_observation_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    source_family: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    reporting_year: Mapped[int | None] = mapped_column(Integer, index=True)
    publication_folder: Mapped[str] = mapped_column(String(80), nullable=False, default="root")
    republication_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_file_identity: Mapped[str] = mapped_column(String(255), nullable=False)
    current_company_name: Mapped[str | None] = mapped_column(String(255), index=True)
    historical_company_name: Mapped[str | None] = mapped_column(String(255))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_organizations.id"), index=True)
    resolution_status: Mapped[str] = mapped_column(String(40), nullable=False, default="UNMATCHED", index=True)
    rate_class_source: Mapped[str | None] = mapped_column(String(160))
    rate_class_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_rate_classes.id"))
    customer_or_connections: Mapped[str | None] = mapped_column(String(80))
    cause_of_interruption: Mapped[str | None] = mapped_column(String(160), index=True)
    source_field_name: Mapped[str] = mapped_column(String(255), nullable=False)
    canonical_field: Mapped[str | None] = mapped_column(String(160), index=True)
    value_text: Mapped[str | None] = mapped_column(Text)
    value_numeric: Mapped[float | None] = mapped_column(Numeric(18, 6))
    unit: Mapped[str | None] = mapped_column(String(40))
    grain: Mapped[str] = mapped_column(String(120), nullable=False)
    source_value_status: Mapped[str] = mapped_column(String(40), nullable=False, default="PUBLISHED")
    zero_semantics: Mapped[str | None] = mapped_column(String(40))
    publisher_transformation: Mapped[str | None] = mapped_column(String(80))
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="ingested")
    is_latest_republication: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedOebDistributorProfile(TimestampMixin, Base):
    __tablename__ = "cur_oeb_distributor_profile"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_cur_oeb_distributor_profile_org"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_organizations.id"), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    current_status: Mapped[str] = mapped_column(String(40), nullable=False)
    historical_names: Mapped[str | None] = mapped_column(Text)
    successor_name: Mapped[str | None] = mapped_column(String(255))
    predecessor_name: Mapped[str | None] = mapped_column(String(255))
    generic_rate_classes: Mapped[str | None] = mapped_column(Text)
    service_territory: Mapped[str | None] = mapped_column(Text)
    available_start_year: Mapped[int | None] = mapped_column(Integer)
    available_end_year: Mapped[int | None] = mapped_column(Integer)
    latest_reporting_year: Mapped[int | None] = mapped_column(Integer)
    republication_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")


class CuratedOebCustomerConnection(Base):
    __tablename__ = "cur_oeb_customer_connection"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "reporting_year",
            "rate_class_id",
            "customer_or_connections",
            "is_latest_republication",
            "source_report_version_id",
            name="uq_cur_oeb_customer_connection_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False)
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_organizations.id"), index=True)
    organization_name: Mapped[str | None] = mapped_column(String(255))
    historical_company_name: Mapped[str | None] = mapped_column(String(255))
    resolution_status: Mapped[str] = mapped_column(String(40), nullable=False)
    reporting_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    rate_class_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_rate_classes.id"))
    rate_class: Mapped[str | None] = mapped_column(String(160))
    customer_or_connections: Mapped[str | None] = mapped_column(String(80))
    total_count: Mapped[float | None] = mapped_column(Numeric(18, 6))
    customer_growth_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    connection_growth_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    rate_class_mix_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    zero_semantics: Mapped[str | None] = mapped_column(String(40))
    publisher_transformation: Mapped[str | None] = mapped_column(String(80))
    is_latest_republication: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedOebDemandConsumption(Base):
    __tablename__ = "cur_oeb_demand_consumption"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "reporting_year",
            "rate_class_id",
            "customer_or_connections",
            "source_report_version_id",
            name="uq_cur_oeb_demand_consumption_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False)
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_organizations.id"), index=True)
    organization_name: Mapped[str | None] = mapped_column(String(255))
    historical_company_name: Mapped[str | None] = mapped_column(String(255))
    resolution_status: Mapped[str] = mapped_column(String(40), nullable=False)
    reporting_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    rate_class_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_rate_classes.id"))
    rate_class: Mapped[str | None] = mapped_column(String(160))
    customer_or_connections: Mapped[str | None] = mapped_column(String(80))
    consumption_kwh: Mapped[float | None] = mapped_column(Numeric(18, 6))
    consumption_mwh: Mapped[float | None] = mapped_column(Numeric(18, 6))
    demand_kw: Mapped[float | None] = mapped_column(Numeric(18, 6))
    yoy_consumption_growth_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    yoy_demand_growth_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    rate_class_consumption_mix_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    unit_consumption: Mapped[str] = mapped_column(String(16), nullable=False, default="kWh")
    unit_demand: Mapped[str] = mapped_column(String(16), nullable=False, default="kW")
    zero_semantics: Mapped[str | None] = mapped_column(String(40))
    publisher_transformation: Mapped[str | None] = mapped_column(String(80))
    is_latest_republication: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedOebReliability(Base):
    __tablename__ = "cur_oeb_reliability"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "reporting_year",
            "cause_of_interruption",
            "source_report_version_id",
            name="uq_cur_oeb_reliability_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False)
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_organizations.id"), index=True)
    organization_name: Mapped[str | None] = mapped_column(String(255))
    historical_company_name: Mapped[str | None] = mapped_column(String(255))
    resolution_status: Mapped[str] = mapped_column(String(40), nullable=False)
    reporting_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    cause_of_interruption: Mapped[str | None] = mapped_column(String(160), index=True)
    saidi_total: Mapped[float | None] = mapped_column(Numeric(18, 6))
    saifi_total: Mapped[float | None] = mapped_column(Numeric(18, 6))
    caidi: Mapped[float | None] = mapped_column(Numeric(18, 6))
    interruption_count: Mapped[float | None] = mapped_column(Numeric(18, 6))
    customer_interruptions: Mapped[float | None] = mapped_column(Numeric(18, 6))
    customer_hours: Mapped[float | None] = mapped_column(Numeric(18, 6))
    yoy_saidi_change: Mapped[float | None] = mapped_column(Numeric(18, 6))
    yoy_saifi_change: Mapped[float | None] = mapped_column(Numeric(18, 6))
    yoy_caidi_change: Mapped[float | None] = mapped_column(Numeric(18, 6))
    cause_share_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    zero_semantics: Mapped[str | None] = mapped_column(String(40))
    publisher_transformation: Mapped[str | None] = mapped_column(String(80))
    is_latest_republication: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedOebServiceQuality(Base):
    __tablename__ = "cur_oeb_service_quality"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "reporting_year",
            "measure_key",
            "source_report_version_id",
            name="uq_cur_oeb_service_quality_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False)
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_organizations.id"), index=True)
    organization_name: Mapped[str | None] = mapped_column(String(255))
    historical_company_name: Mapped[str | None] = mapped_column(String(255))
    resolution_status: Mapped[str] = mapped_column(String(40), nullable=False)
    reporting_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    measure_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    measure_value: Mapped[float | None] = mapped_column(Numeric(18, 6))
    unit: Mapped[str] = mapped_column(String(40), nullable=False, default="percent")
    yoy_change: Mapped[float | None] = mapped_column(Numeric(18, 6))
    zero_semantics: Mapped[str | None] = mapped_column(String(40))
    publisher_transformation: Mapped[str | None] = mapped_column(String(80))
    is_latest_republication: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedOebBenchmark(Base):
    __tablename__ = "cur_oeb_benchmark"
    __table_args__ = (
        UniqueConstraint(
            "reporting_year",
            "metric_key",
            "organization_id",
            name="uq_cur_oeb_benchmark_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reporting_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    metric_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ref_organizations.id"), nullable=False, index=True)
    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    organization_value: Mapped[float | None] = mapped_column(Numeric(18, 6))
    peer_median: Mapped[float | None] = mapped_column(Numeric(18, 6))
    peer_percentile: Mapped[float | None] = mapped_column(Numeric(12, 4))
    rank_highest: Mapped[int | None] = mapped_column(Integer)
    yoy_change: Mapped[float | None] = mapped_column(Numeric(18, 6))
    benchmark_population_definition: Mapped[str] = mapped_column(String(255), nullable=False)
    benchmark_n: Mapped[int] = mapped_column(Integer, nullable=False)
    excluded_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unit: Mapped[str | None] = mapped_column(String(40))
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OebBackfillProgress(TimestampMixin, Base):
    __tablename__ = "ops_oeb_backfill_progress"
    __table_args__ = (UniqueConstraint("adapter_key", name="uq_ops_oeb_backfill_adapter"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    adapter_key: Mapped[str] = mapped_column(String(80), nullable=False)
    files_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_source_file_identity: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="idle")
