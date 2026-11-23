from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data_platform.models.base import Base, TimestampMixin
from data_platform.models.geography import Geography


class Metric(TimestampMixin, Base):
    __tablename__ = "sem_metrics"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(String(80), nullable=False)
    unit_symbol: Mapped[str] = mapped_column(String(24), nullable=False)
    measure_type: Mapped[str] = mapped_column(String(40), nullable=False)
    aggregation_behavior: Mapped[str] = mapped_column(String(40), nullable=False)
    frequency: Mapped[str] = mapped_column(String(40), nullable=False)
    domain: Mapped[str] = mapped_column(String(80), nullable=False)
    methodology: Mapped[str] = mapped_column(Text, nullable=False)
    source_definition: Mapped[str] = mapped_column(Text, nullable=False)
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metric_name: Mapped[str | None] = mapped_column(String(255))
    business_definition: Mapped[str | None] = mapped_column(Text)
    technical_definition: Mapped[str | None] = mapped_column(Text)
    subdomain: Mapped[str | None] = mapped_column(String(80))
    aggregation_type: Mapped[str | None] = mapped_column(String(80))
    time_grain: Mapped[str | None] = mapped_column(String(80))
    geographic_grain: Mapped[str | None] = mapped_column(String(80))
    calculation_type: Mapped[str | None] = mapped_column(String(40))
    formula: Mapped[str | None] = mapped_column(Text)
    source_metric: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    derived_metric: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    steward: Mapped[str | None] = mapped_column(String(120))
    certification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="draft")
    quality_status: Mapped[str | None] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    effective_from: Mapped[str | None] = mapped_column(String(20))
    effective_to: Mapped[str | None] = mapped_column(String(20))
    known_limitations: Mapped[str | None] = mapped_column(Text)
    api_endpoint: Mapped[str | None] = mapped_column(String(255))
    metric_health: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    last_successful_calculation: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entity_scope: Mapped[str | None] = mapped_column(String(160))
    geographic_scope: Mapped[str | None] = mapped_column(String(160))
    customer_scope: Mapped[str | None] = mapped_column(String(160))
    rate_class_scope: Mapped[str | None] = mapped_column(String(160))
    system_boundary: Mapped[str | None] = mapped_column(String(255))
    gross_net_context: Mapped[str | None] = mapped_column(String(80))
    embedded_generation_context: Mapped[str | None] = mapped_column(String(80))
    publisher_slug: Mapped[str | None] = mapped_column(String(80))
    publisher_imputed_zeros: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    suitable_for_utility_benchmarking: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    joinable_via_utility_master: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    classification: Mapped[str | None] = mapped_column(String(40))
    formula_version: Mapped[str | None] = mapped_column(String(32))
    null_rule: Mapped[str | None] = mapped_column(Text)
    zero_denominator_rule: Mapped[str | None] = mapped_column(String(80))
    join_rule: Mapped[str | None] = mapped_column(Text)
    allowed_rollups: Mapped[str | None] = mapped_column(Text)
    methodology_owner: Mapped[str | None] = mapped_column(String(120))
    ieso_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ieso_settlement_equation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reproducibility_status: Mapped[str | None] = mapped_column(String(80))
    settlement_reproducibility: Mapped[str | None] = mapped_column(String(80))
    population_scope: Mapped[str | None] = mapped_column(String(255))
    native_grain: Mapped[str | None] = mapped_column(String(80))
    claim_type: Mapped[str | None] = mapped_column(String(40))
    canonical_product_slug: Mapped[str | None] = mapped_column(String(160))
    lifecycle_status: Mapped[str] = mapped_column(String(40), nullable=False, default="ACTIVE")


class ProductDomain(TimestampMixin, Base):
    """Commercial/taxonomy domain. Distinct from a data product's operational health."""

    __tablename__ = "prd_domains"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class ProductFamily(TimestampMixin, Base):
    """Taxonomy grouping. Potential members are not commercial products until released."""

    __tablename__ = "prd_product_families"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    domain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_domains.id"), nullable=False
    )


class ProductFamilyMember(TimestampMixin, Base):
    __tablename__ = "prd_product_family_members"
    __table_args__ = (UniqueConstraint("family_id", "planned_slug", name="uq_prd_family_member_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_product_families.id"), nullable=False
    )
    planned_slug: Mapped[str] = mapped_column(String(160), nullable=False)
    planned_name: Mapped[str] = mapped_column(String(255), nullable=False)
    member_status: Mapped[str] = mapped_column(String(40), nullable=False, default="potential")
    data_product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id")
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class DataProduct(TimestampMixin, Base):
    __tablename__ = "prd_data_products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(String(80), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(80), nullable=False)
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    product_status: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    update_frequency: Mapped[str] = mapped_column(String(40), nullable=False)
    freshness_target: Mapped[str] = mapped_column(String(80), nullable=False)
    freshness_target_hours: Mapped[int] = mapped_column(nullable=False, default=36)
    access_tier: Mapped[str] = mapped_column(String(40), nullable=False)
    documentation_path: Mapped[str] = mapped_column(String(500), nullable=False)
    grain: Mapped[str] = mapped_column(String(120), nullable=False)
    contract_path: Mapped[str] = mapped_column(String(500), nullable=False)
    composition_status: Mapped[str] = mapped_column(String(40), nullable=False, default="single_asset")
    product_health: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    product_maturity: Mapped[str] = mapped_column(String(40), nullable=False, default="DRAFT")
    product_coverage: Mapped[str] = mapped_column(String(40), nullable=False, default="MINIMAL")
    product_family_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_product_families.id")
    )
    current_release_scope: Mapped[str | None] = mapped_column(Text)
    reporting_frequency: Mapped[str | None] = mapped_column(String(80))
    expected_publication_delay_hours: Mapped[float | None] = mapped_column()
    expected_complete_after_hours: Mapped[float | None] = mapped_column()
    market_timezone: Mapped[str | None] = mapped_column(String(40))
    reporting_calendar: Mapped[str | None] = mapped_column(String(80))
    partial_period_policy: Mapped[str | None] = mapped_column(String(80))
    historical_completeness_policy: Mapped[str | None] = mapped_column(String(80))
    lifecycle: Mapped[str] = mapped_column(String(40), nullable=False, default="BETA")
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False, default="OPEN")
    commercial_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    api_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    download_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    catalogue_family: Mapped[str | None] = mapped_column(String(120))
    customer_problem: Mapped[str | None] = mapped_column(Text)
    intended_users: Mapped[str | None] = mapped_column(Text)

    sources: Mapped[list[DataProductSource]] = relationship(back_populates="data_product")
    metrics: Mapped[list[DataProductMetric]] = relationship(back_populates="data_product")
    geographies: Mapped[list[DataProductGeography]] = relationship(back_populates="data_product")


class DataProductSource(Base):
    __tablename__ = "prd_data_product_sources"
    __table_args__ = (UniqueConstraint("data_product_id", "source_dataset_id", name="uq_prd_product_source"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id"), nullable=False
    )
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(40), nullable=False, default="PRIMARY")
    dependency_lifecycle: Mapped[str] = mapped_column(String(40), nullable=False, default="ACTIVE")
    required_for_current_release: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    relationship_kind: Mapped[str] = mapped_column(String(40), nullable=False, default="DEPENDENCY")
    notes: Mapped[str | None] = mapped_column(Text)

    data_product: Mapped[DataProduct] = relationship(back_populates="sources")


class DataProductMetric(Base):
    __tablename__ = "prd_data_product_metrics"
    __table_args__ = (UniqueConstraint("data_product_id", "metric_id", name="uq_prd_product_metric"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id"), nullable=False
    )
    metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False
    )
    in_current_release: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    data_product: Mapped[DataProduct] = relationship(back_populates="metrics")
    metric: Mapped[Metric] = relationship()


class DataProductGeography(Base):
    __tablename__ = "prd_data_product_geographies"
    __table_args__ = (UniqueConstraint("data_product_id", "geography_id", name="uq_prd_product_geo"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prd_data_products.id"), nullable=False
    )
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )

    data_product: Mapped[DataProduct] = relationship(back_populates="geographies")
    geography: Mapped[Geography] = relationship()
