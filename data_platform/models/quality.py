from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base


class QualityRuleResult(Base):
    __tablename__ = "dq_rule_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(80), nullable=False)
    rule_name: Mapped[str] = mapped_column(String(160), nullable=False)
    dimension: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    target_dataset: Mapped[str] = mapped_column(String(160), nullable=False)
    threshold: Mapped[str | None] = mapped_column(String(80))
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    observed_value: Mapped[float | None] = mapped_column(Numeric(18, 6))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict | None] = mapped_column(JSONB)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CompletenessAssessment(Base):
    __tablename__ = "dq_completeness_assessments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    source_ingestion_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), index=True
    )
    data_product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id")
    )
    completeness_state: Mapped[str] = mapped_column(String(40), nullable=False)
    quality_origin: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN")
    timeliness_state: Mapped[str | None] = mapped_column(String(40))
    expected_closed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    observed_closed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_partial_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    details: Mapped[dict | None] = mapped_column(JSONB)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MissingObservation(Base):
    __tablename__ = "dq_missing_observations"
    __table_args__ = (
        UniqueConstraint(
            "source_dataset_id",
            "market_date",
            "hour_ending",
            name="uq_dq_missing_observation_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    source_ingestion_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id")
    )
    data_product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id")
    )
    market_date: Mapped[date] = mapped_column(Date, nullable=False)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    completeness_state: Mapped[str] = mapped_column(String(40), nullable=False)
    root_cause: Mapped[str] = mapped_column(String(40), nullable=False)
    quality_origin: Mapped[str] = mapped_column(String(20), nullable=False, default="SOURCE")
    source_row_context: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RecordFate(Base):
    """Audit trail for records that did not become curated observations."""

    __tablename__ = "dq_record_fates"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False, index=True
    )
    source_row_number: Mapped[int | None] = mapped_column(Integer)
    source_record_reference: Mapped[str | None] = mapped_column(String(160))
    fate: Mapped[str] = mapped_column(String(40), nullable=False)
    root_cause: Mapped[str] = mapped_column(String(40), nullable=False, default="UNKNOWN")
    quality_origin: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN")
    details: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class HealthAssessment(Base):
    __tablename__ = "dq_health_assessments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    health_status: Mapped[str] = mapped_column(String(40), nullable=False)
    source_health: Mapped[str | None] = mapped_column(String(40))
    pipeline_health: Mapped[str | None] = mapped_column(String(40))
    dataset_health: Mapped[str | None] = mapped_column(String(40))
    metric_health: Mapped[str | None] = mapped_column(String(40))
    completeness_state: Mapped[str | None] = mapped_column(String(40))
    freshness_state: Mapped[str | None] = mapped_column(String(40))
    quality_origin: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN")
    details: Mapped[dict | None] = mapped_column(JSONB)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
