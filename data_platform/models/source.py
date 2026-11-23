from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data_platform.models.base import Base, TimestampMixin


class Publisher(TimestampMixin, Base):
    __tablename__ = "src_publishers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(80), nullable=False)
    organization_type: Mapped[str] = mapped_column(String(80), nullable=False)
    homepage: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    publisher_type: Mapped[str | None] = mapped_column(String(80))
    domain: Mapped[str | None] = mapped_column(String(80))
    open_data_url: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="ACTIVE")

    datasets: Mapped[list[SourceDataset]] = relationship(back_populates="publisher")


class SourceCategory(TimestampMixin, Base):
    __tablename__ = "src_categories"
    __table_args__ = (UniqueConstraint("publisher_id", "slug", name="uq_src_category_publisher_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publisher_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_publishers.id"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False, default="subject")
    description: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class SourceDataset(TimestampMixin, Base):
    __tablename__ = "src_datasets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publisher_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_publishers.id"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(String(80), nullable=False)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(80), nullable=False)
    geographic_coverage: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    access_method: Mapped[str] = mapped_column(String(40), nullable=False)
    source_format: Mapped[str] = mapped_column(String(40), nullable=False)
    expected_frequency: Mapped[str] = mapped_column(String(40), nullable=False)
    historical_start: Mapped[str | None] = mapped_column(String(20))
    historical_end: Mapped[str | None] = mapped_column(String(20))
    licence_name: Mapped[str] = mapped_column(String(255), nullable=False)
    licence_url: Mapped[str] = mapped_column(String(500), nullable=False)
    authoritative_status: Mapped[str] = mapped_column(String(40), nullable=False)
    ingestion_priority: Mapped[int] = mapped_column(nullable=False, default=100)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_categories.id")
    )
    canonical_source_name: Mapped[str | None] = mapped_column(String(255))
    report_description_url: Mapped[str | None] = mapped_column(String(1000))
    public_report_base_url: Mapped[str | None] = mapped_column(String(1000))
    source_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    report_frequency: Mapped[str] = mapped_column(String(80), nullable=False, default="unknown")
    data_grain: Mapped[str] = mapped_column(String(160), nullable=False, default="unknown")
    market_context: Mapped[str | None] = mapped_column(String(120))
    historical_data_available: Mapped[bool | None] = mapped_column(Boolean)
    historical_source_reference: Mapped[str | None] = mapped_column(Text)
    catalog_first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    catalog_last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_catalog_change_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    productization_status: Mapped[str] = mapped_column(String(40), nullable=False, default="discovered")
    commercial_relevance_score: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    catalog_fingerprint: Mapped[str | None] = mapped_column(String(64))
    is_featured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id")
    )
    identity_key: Mapped[str | None] = mapped_column(String(255), index=True)
    reporting_frequency: Mapped[str | None] = mapped_column(String(80))
    expected_publication_delay_hours: Mapped[float | None] = mapped_column(Float)
    expected_complete_after_hours: Mapped[float | None] = mapped_column(Float)
    market_timezone: Mapped[str | None] = mapped_column(String(40))
    reporting_calendar: Mapped[str | None] = mapped_column(String(80))
    partial_period_policy: Mapped[str | None] = mapped_column(String(80))
    historical_completeness_policy: Mapped[str | None] = mapped_column(String(80))
    source_health: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    source_retention_type: Mapped[str] = mapped_column(String(40), nullable=False, default="UNKNOWN")
    source_class: Mapped[str | None] = mapped_column(String(40))
    published_retention_days: Mapped[int | None] = mapped_column(Integer)
    archive_available: Mapped[bool | None] = mapped_column(Boolean)
    capture_priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    historical_loss_risk: Mapped[str] = mapped_column(String(40), nullable=False, default="UNKNOWN")
    first_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_publicly_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    no_longer_in_public_window_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dataset_family: Mapped[str | None] = mapped_column(String(80))
    regulatory_section: Mapped[str | None] = mapped_column(String(80))
    energy_type: Mapped[str | None] = mapped_column(String(40))
    regulated_entity_type: Mapped[str | None] = mapped_column(String(80))
    subject_area: Mapped[str | None] = mapped_column(String(80))
    current_file_url: Mapped[str | None] = mapped_column(String(2000))
    archive_count: Mapped[int | None] = mapped_column(Integer)
    historical_start_year: Mapped[str | None] = mapped_column(String(20))
    last_publisher_update: Mapped[str | None] = mapped_column(String(80))
    access_level: Mapped[str | None] = mapped_column(String(80))
    catalog_change_status: Mapped[str | None] = mapped_column(String(40))
    profiling_status: Mapped[str] = mapped_column(String(40), nullable=False, default="not_profiled")
    commercial_relevance: Mapped[str | None] = mapped_column(String(40))
    publication_date: Mapped[str | None] = mapped_column(String(80))
    revision_date: Mapped[str | None] = mapped_column(String(80))
    publication_version: Mapped[str | None] = mapped_column(String(80))
    supersedes: Mapped[str | None] = mapped_column(String(2000))
    correction_notice: Mapped[str | None] = mapped_column(Text)
    licence: Mapped[str | None] = mapped_column(String(255))

    publisher: Mapped[Publisher] = relationship(back_populates="datasets")
    ingestions: Mapped[list[SourceIngestion]] = relationship(back_populates="source_dataset")


class SourceIngestion(Base):
    __tablename__ = "src_ingestions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(40), nullable=False)
    source_file_name: Mapped[str | None] = mapped_column(String(255))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    file_size_bytes: Mapped[int | None] = mapped_column()
    raw_storage_path: Mapped[str | None] = mapped_column(String(1000))
    source_modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    row_count: Mapped[int | None] = mapped_column()
    records_parsed: Mapped[int | None] = mapped_column()
    records_published: Mapped[int | None] = mapped_column()
    source_records_discovered: Mapped[int | None] = mapped_column()
    source_records_downloaded: Mapped[int | None] = mapped_column()
    source_records_parsed: Mapped[int | None] = mapped_column()
    source_records_parse_failed: Mapped[int | None] = mapped_column()
    source_records_standardized: Mapped[int | None] = mapped_column()
    source_records_standardization_failed: Mapped[int | None] = mapped_column()
    source_records_quality_rejected: Mapped[int | None] = mapped_column()
    source_records_duplicate: Mapped[int | None] = mapped_column()
    source_records_published: Mapped[int | None] = mapped_column()
    source_records_updated: Mapped[int | None] = mapped_column()
    source_records_unchanged: Mapped[int | None] = mapped_column()
    quality_origin: Mapped[str | None] = mapped_column(String(20))
    completeness_state: Mapped[str | None] = mapped_column(String(40))
    duration_ms: Mapped[int | None] = mapped_column()
    error_message: Mapped[str | None] = mapped_column(Text)
    schema_fingerprint: Mapped[str | None] = mapped_column(String(64))
    pipeline_version: Mapped[str] = mapped_column(String(32), nullable=False)
    duplicate_of_artifact: Mapped[bool] = mapped_column(default=False, nullable=False)
    http_etag: Mapped[str | None] = mapped_column(String(255))
    http_last_modified: Mapped[str | None] = mapped_column(String(255))
    capture_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_capture_runs.id")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    source_dataset: Mapped[SourceDataset] = relationship(back_populates="ingestions")


class RawArtifact(Base):
    __tablename__ = "src_raw_artifacts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(120))
    first_seen_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    first_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_publicly_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    no_longer_in_public_window_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
