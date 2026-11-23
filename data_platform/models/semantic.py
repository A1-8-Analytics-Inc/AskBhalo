from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base, TimestampMixin


class DatasetFormat(Base):
    __tablename__ = "src_dataset_formats"
    __table_args__ = (UniqueConstraint("source_dataset_id", "format_name", name="uq_src_dataset_format"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    format_name: Mapped[str] = mapped_column(String(40), nullable=False)
    current_url: Mapped[str | None] = mapped_column(String(1000))


class DatasetCategoryMap(Base):
    __tablename__ = "src_dataset_category_map"
    __table_args__ = (UniqueConstraint("source_dataset_id", "category_id", name="uq_src_dataset_category"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_categories.id"), nullable=False
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class CatalogScan(Base):
    __tablename__ = "src_catalog_scans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publisher_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_publishers.id"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    datasets_seen: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    changed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    removed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)


class CatalogChange(Base):
    __tablename__ = "src_catalog_changes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    catalog_scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_catalog_scans.id"), nullable=False, index=True
    )
    source_dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id")
    )
    change_type: Mapped[str] = mapped_column(String(40), nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(80))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SourcePrioritization(TimestampMixin, Base):
    __tablename__ = "src_prioritization"

    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), primary_key=True
    )
    customer_relevance: Mapped[float | None] = mapped_column(Float)
    product_relevance: Mapped[float | None] = mapped_column(Float)
    commercial_potential: Mapped[float | None] = mapped_column(Float)
    historical_depth: Mapped[float | None] = mapped_column(Float)
    refresh_frequency_score: Mapped[float | None] = mapped_column(Float)
    source_stability: Mapped[float | None] = mapped_column(Float)
    data_quality_score: Mapped[float | None] = mapped_column(Float)
    integration_value: Mapped[float | None] = mapped_column(Float)
    semantic_value: Mapped[float | None] = mapped_column(Float)
    implementation_complexity: Mapped[float | None] = mapped_column(Float)
    maintenance_complexity: Mapped[float | None] = mapped_column(Float)
    weighted_score: Mapped[float | None] = mapped_column(Float)
    priority_band: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    customer_value: Mapped[float | None] = mapped_column(Float)
    cross_publisher_value: Mapped[float | None] = mapped_column(Float)
    utility_entity_value: Mapped[float | None] = mapped_column(Float)
    metric_richness: Mapped[float | None] = mapped_column(Float)
    geographic_value: Mapped[float | None] = mapped_column(Float)
    reference_data_value: Mapped[float | None] = mapped_column(Float)
    schema_complexity: Mapped[float | None] = mapped_column(Float)
    data_quality_risk: Mapped[float | None] = mapped_column(Float)


class CanonicalDataElement(TimestampMixin, Base):
    __tablename__ = "sem_canonical_elements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_data_type: Mapped[str] = mapped_column(String(80), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(80))
    domain: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")


class DataElement(TimestampMixin, Base):
    __tablename__ = "sem_data_elements"
    __table_args__ = (
        UniqueConstraint("source_dataset_id", "source_field_name", name="uq_sem_data_element_field"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    source_field_name: Mapped[str] = mapped_column(String(160), nullable=False)
    canonical_field_name: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    physical_data_type: Mapped[str] = mapped_column(String(80), nullable=False)
    canonical_data_type: Mapped[str] = mapped_column(String(80), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(80))
    nullable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    grain: Mapped[str] = mapped_column(String(160), nullable=False)
    example_value: Mapped[str | None] = mapped_column(String(160))
    source_definition: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_definition: Mapped[str] = mapped_column(Text, nullable=False)
    sensitivity_classification: Mapped[str] = mapped_column(String(40), nullable=False, default="public")
    quality_criticality: Mapped[str] = mapped_column(String(40), nullable=False, default="standard")
    is_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_measure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_dimension: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    zero_semantics: Mapped[str | None] = mapped_column(String(40))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")


class FieldElementMap(TimestampMixin, Base):
    __tablename__ = "sem_field_element_maps"
    __table_args__ = (
        UniqueConstraint("data_element_id", "canonical_element_id", "version", name="uq_sem_field_element_map"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_element_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_data_elements.id"), nullable=False
    )
    canonical_element_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_canonical_elements.id"), nullable=False
    )
    mapping_type: Mapped[str] = mapped_column(String(40), nullable=False, default="exact")
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    notes: Mapped[str | None] = mapped_column(Text)


class GlossaryTerm(TimestampMixin, Base):
    __tablename__ = "sem_glossary_terms"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    term: Mapped[str] = mapped_column(String(160), nullable=False)
    preferred_term: Mapped[str] = mapped_column(String(160), nullable=False)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    business_definition: Mapped[str] = mapped_column(Text, nullable=False)
    technical_definition: Mapped[str] = mapped_column(Text, nullable=False)
    source_definition: Mapped[str | None] = mapped_column(Text)
    canonical_definition: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(String(80), nullable=False)
    subdomain: Mapped[str | None] = mapped_column(String(80))
    jurisdiction: Mapped[str] = mapped_column(String(80), nullable=False, default="ontario")
    source_authority: Mapped[str | None] = mapped_column(String(160))
    synonyms_text: Mapped[str | None] = mapped_column(Text)
    acronyms_text: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    steward: Mapped[str | None] = mapped_column(String(120))
    effective_from: Mapped[str | None] = mapped_column(String(20))
    effective_to: Mapped[str | None] = mapped_column(String(20))


class TermRelation(TimestampMixin, Base):
    __tablename__ = "sem_term_relations"
    __table_args__ = (
        UniqueConstraint("from_term_id", "to_term_id", "relation_type", name="uq_sem_term_relation"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    from_term_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_glossary_terms.id"), nullable=False
    )
    to_term_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_glossary_terms.id"), nullable=False
    )
    relation_type: Mapped[str] = mapped_column(String(40), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class SemanticEdge(TimestampMixin, Base):
    """Generic graph-ready relationship stored in PostgreSQL."""

    __tablename__ = "sem_graph_edges"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    source_entity_id: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    relationship_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    target_entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    target_entity_id: Mapped[str] = mapped_column(String(160), nullable=False)
    confidence: Mapped[str] = mapped_column(String(40), nullable=False, default="high")
    relationship_status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")
    valid_from: Mapped[str | None] = mapped_column(String(20))
    valid_to: Mapped[str | None] = mapped_column(String(20))
    provenance: Mapped[str | None] = mapped_column(String(255))
    extra: Mapped[dict | None] = mapped_column(JSONB)


class CuratedAsset(TimestampMixin, Base):
    __tablename__ = "prd_curated_assets"
    __table_args__ = (UniqueConstraint("data_product_id", "slug", name="uq_prd_curated_asset"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    grain: Mapped[str] = mapped_column(String(255), nullable=False)
    measurement_type: Mapped[str] = mapped_column(String(40), nullable=False)
    physical_table: Mapped[str | None] = mapped_column(String(160))
    contract_path: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    lifecycle: Mapped[str] = mapped_column(String(40), nullable=False, default="PLANNED")
    in_current_contract: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    health_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    reporting_frequency: Mapped[str | None] = mapped_column(String(80))
    expected_publication_delay_hours: Mapped[float | None] = mapped_column(Float)
    expected_complete_after_hours: Mapped[float | None] = mapped_column(Float)
    market_timezone: Mapped[str | None] = mapped_column(String(40))
    reporting_calendar: Mapped[str | None] = mapped_column(String(80))
    partial_period_policy: Mapped[str | None] = mapped_column(String(80))
    historical_completeness_policy: Mapped[str | None] = mapped_column(String(80))


class CoverageMatrixRow(TimestampMixin, Base):
    __tablename__ = "prd_coverage_matrix"
    __table_args__ = (
        UniqueConstraint(
            "data_product_id",
            "source_dataset_id",
            "metric_id",
            name="uq_prd_coverage_matrix",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id"), nullable=False
    )
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    metric_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("sem_metrics.id"))
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    dependency_lifecycle: Mapped[str] = mapped_column(String(40), nullable=False, default="PLANNED")
    required_for_current_release: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    relationship_kind: Mapped[str] = mapped_column(String(40), nullable=False, default="DEPENDENCY")
    notes: Mapped[str | None] = mapped_column(Text)
