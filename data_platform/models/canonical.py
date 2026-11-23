"""Increment 03.2 canonical contracts, consumer portfolio, formulas, settlement, backlog."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base, TimestampMixin


class CanonicalProduct(TimestampMixin, Base):
    """Logical governed data contract. Not a commercial API and not one SQL table."""

    __tablename__ = "can_products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(8), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    grain: Mapped[str] = mapped_column(String(255), nullable=False)
    native_grains: Mapped[str] = mapped_column(String(255), nullable=False)
    business_key_notes: Mapped[str] = mapped_column(Text, nullable=False)
    vintage_strategy: Mapped[str] = mapped_column(Text, nullable=False)
    population_scope: Mapped[str] = mapped_column(Text, nullable=False)
    commercial_exposed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    contract_path: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="DATA_CONTRACTED")


class CanonicalPhysicalAsset(TimestampMixin, Base):
    __tablename__ = "can_physical_assets"
    __table_args__ = (UniqueConstraint("canonical_product_id", "slug", name="uq_can_physical_asset"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    canonical_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("can_products.id"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    physical_table: Mapped[str | None] = mapped_column(String(160))
    grain: Mapped[str] = mapped_column(String(255), nullable=False)
    native_grain: Mapped[str] = mapped_column(String(40), nullable=False)
    business_key: Mapped[str] = mapped_column(Text, nullable=False)
    vintage_in_business_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    lifecycle: Mapped[str] = mapped_column(String(40), nullable=False, default="PLANNED")
    notes: Mapped[str | None] = mapped_column(Text)


class CanonicalField(TimestampMixin, Base):
    __tablename__ = "can_fields"
    __table_args__ = (UniqueConstraint("canonical_product_id", "canonical_field", name="uq_can_field"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    canonical_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("can_products.id"), nullable=False, index=True
    )
    canonical_field: Mapped[str] = mapped_column(String(160), nullable=False)
    business_name: Mapped[str] = mapped_column(String(255), nullable=False)
    technical_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    field_role: Mapped[str] = mapped_column(String(40), nullable=False)
    value_origin: Mapped[str] = mapped_column(String(40), nullable=False)
    metric_classification: Mapped[str | None] = mapped_column(String(40))
    source_publisher: Mapped[str | None] = mapped_column(String(80))
    source_dataset: Mapped[str | None] = mapped_column(String(255))
    source_field: Mapped[str | None] = mapped_column(String(255))
    source_report_version: Mapped[str | None] = mapped_column(String(80))
    source_definition: Mapped[str | None] = mapped_column(Text)
    ask_bhalo_definition: Mapped[str] = mapped_column(Text, nullable=False)
    data_type: Mapped[str] = mapped_column(String(40), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(40))
    grain: Mapped[str] = mapped_column(String(80), nullable=False)
    primary_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    natural_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    time_grain: Mapped[str | None] = mapped_column(String(40))
    time_zone: Mapped[str | None] = mapped_column(String(40))
    market_date_semantics: Mapped[str | None] = mapped_column(String(80))
    hour_ending_semantics: Mapped[str | None] = mapped_column(String(80))
    geography: Mapped[str | None] = mapped_column(String(80))
    entity_scope: Mapped[str | None] = mapped_column(String(160))
    market_horizon: Mapped[str | None] = mapped_column(String(40))
    pricing_location: Mapped[str | None] = mapped_column(String(80))
    reserve_class: Mapped[str | None] = mapped_column(String(40))
    direction: Mapped[str | None] = mapped_column(String(40))
    fuel_type: Mapped[str | None] = mapped_column(String(40))
    population_scope: Mapped[str | None] = mapped_column(String(255))
    nullable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    null_rule: Mapped[str | None] = mapped_column(Text)
    zero_rule: Mapped[str | None] = mapped_column(Text)
    transformation: Mapped[str | None] = mapped_column(Text)
    formula: Mapped[str | None] = mapped_column(Text)
    formula_version: Mapped[str | None] = mapped_column(String(32))
    aggregation_behavior: Mapped[str | None] = mapped_column(String(80))
    allowed_aggregations: Mapped[str | None] = mapped_column(Text)
    join_rule: Mapped[str | None] = mapped_column(Text)
    join_keys: Mapped[str | None] = mapped_column(Text)
    comparability_requirement: Mapped[str | None] = mapped_column(Text)
    quality_rules: Mapped[str | None] = mapped_column(Text)
    freshness_rule: Mapped[str | None] = mapped_column(Text)
    history_available: Mapped[str | None] = mapped_column(String(80))
    retention_policy: Mapped[str | None] = mapped_column(String(80))
    lineage: Mapped[str | None] = mapped_column(Text)
    provenance: Mapped[str | None] = mapped_column(Text)
    downstream_products: Mapped[str | None] = mapped_column(Text)
    downstream_metrics: Mapped[str | None] = mapped_column(Text)
    commercial_status: Mapped[str] = mapped_column(String(40), nullable=False, default="internal")
    source_grain: Mapped[str | None] = mapped_column(String(40))
    target_grain: Mapped[str | None] = mapped_column(String(40))
    aggregation_method: Mapped[str | None] = mapped_column(String(80))
    completeness_requirement: Mapped[str | None] = mapped_column(String(80))
    applicability: Mapped[str | None] = mapped_column(Text)
    extra: Mapped[dict | None] = mapped_column(JSONB)


class SourceFieldMapping(TimestampMixin, Base):
    __tablename__ = "can_source_field_mappings"
    __table_args__ = (
        UniqueConstraint(
            "canonical_product",
            "canonical_field",
            "source_dataset_identity",
            name="uq_can_source_field_map",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publisher: Mapped[str] = mapped_column(String(80), nullable=False, default="ieso")
    source_dataset_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"))
    source_dataset_identity: Mapped[str] = mapped_column(String(255), nullable=False)
    source_report_version: Mapped[str | None] = mapped_column(String(80))
    source_field_name: Mapped[str | None] = mapped_column(String(255))
    source_field_path: Mapped[str | None] = mapped_column(String(500))
    source_field_title: Mapped[str | None] = mapped_column(String(255))
    canonical_product: Mapped[str] = mapped_column(String(160), nullable=False)
    canonical_field: Mapped[str] = mapped_column(String(160), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False)
    verified_from: Mapped[str | None] = mapped_column(String(255))
    verified_at: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)


class MetricFormula(TimestampMixin, Base):
    __tablename__ = "gov_metric_formulas"
    __table_args__ = (UniqueConstraint("metric_slug", "formula_version", name="uq_gov_metric_formula_version"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    metric_slug: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    classification: Mapped[str] = mapped_column(String(40), nullable=False)
    formula: Mapped[str] = mapped_column(Text, nullable=False)
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    input_fields: Mapped[str | None] = mapped_column(Text)
    input_metrics: Mapped[str | None] = mapped_column(Text)
    input_products: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    grain: Mapped[str] = mapped_column(String(80), nullable=False)
    null_rule: Mapped[str | None] = mapped_column(Text)
    denominator_rule: Mapped[str | None] = mapped_column(Text)
    aggregation_rule: Mapped[str | None] = mapped_column(Text)
    join_rule: Mapped[str | None] = mapped_column(Text)
    comparability_requirement: Mapped[str | None] = mapped_column(Text)
    methodology_owner: Mapped[str] = mapped_column(String(120), nullable=False, default="Ask Bhalo")
    sign_semantics: Mapped[str | None] = mapped_column(Text)
    equation_reference: Mapped[str | None] = mapped_column(String(160))
    charge_type: Mapped[str | None] = mapped_column(String(40))
    market_manual_reference: Mapped[str | None] = mapped_column(String(255))
    active_status: Mapped[str | None] = mapped_column(String(40))
    effective_date: Mapped[str | None] = mapped_column(String(20))
    required_inputs: Mapped[str | None] = mapped_column(Text)
    reproducibility: Mapped[str | None] = mapped_column(String(80))


class SettlementEquation(TimestampMixin, Base):
    __tablename__ = "gov_settlement_equations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    equation_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    charge_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    charge_type_name: Mapped[str] = mapped_column(String(255), nullable=False)
    market_version: Mapped[str] = mapped_column(String(40), nullable=False, default="MRP_2026")
    source_document: Mapped[str] = mapped_column(String(255), nullable=False)
    document_issue: Mapped[str | None] = mapped_column(String(80))
    active_from: Mapped[str | None] = mapped_column(String(20))
    active_to: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="ACTIVE")
    equation_text: Mapped[str | None] = mapped_column(Text)
    machine_expression: Mapped[str | None] = mapped_column(Text)
    required_public_inputs: Mapped[str | None] = mapped_column(Text)
    required_nonpublic_inputs: Mapped[str | None] = mapped_column(Text)
    reproducibility_status: Mapped[str] = mapped_column(String(80), nullable=False)
    related_products: Mapped[str | None] = mapped_column(Text)
    related_metrics: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)


class MetricSettlementCrosswalk(TimestampMixin, Base):
    """Not a settlement calculator."""

    __tablename__ = "gov_metric_settlement_crosswalk"
    __table_args__ = (UniqueConstraint("metric_slug", "charge_type", name="uq_gov_metric_settlement"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    metric_slug: Mapped[str] = mapped_column(String(120), nullable=False)
    canonical_product: Mapped[str | None] = mapped_column(String(160))
    charge_type: Mapped[str] = mapped_column(String(40), nullable=False)
    charge_type_name: Mapped[str] = mapped_column(String(255), nullable=False)
    market_rules_reference: Mapped[str | None] = mapped_column(String(255))
    source_document: Mapped[str] = mapped_column(String(255), nullable=False)
    document_issue: Mapped[str | None] = mapped_column(String(80))
    effective_date: Mapped[str | None] = mapped_column(String(20))
    relationship_type: Mapped[str] = mapped_column(String(40), nullable=False)
    settlement_resolution: Mapped[str | None] = mapped_column(String(80))
    equation_classification: Mapped[str] = mapped_column(String(40), nullable=False)
    public_reproducibility: Mapped[str] = mapped_column(String(80), nullable=False)
    missing_public_inputs: Mapped[str | None] = mapped_column(Text)
    settlement_claim_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    methodology_version: Mapped[str] = mapped_column(String(32), nullable=False, default="0.1.0")


class ProhibitedCalculation(TimestampMixin, Base):
    __tablename__ = "gov_prohibited_calculations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    left_concept: Mapped[str] = mapped_column(String(255), nullable=False)
    right_concept: Mapped[str] = mapped_column(String(255), nullable=False)
    forbidden_claim: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ConsumerProduct(TimestampMixin, Base):
    """Governed 30-product catalogue member. Catalogue visibility is not data availability."""

    __tablename__ = "prd_consumer_products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_code: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    product_id: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    product_family: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    source_families: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_products: Mapped[str] = mapped_column(Text, nullable=False)
    published_metrics: Mapped[str | None] = mapped_column(Text)
    ieso_equations: Mapped[str | None] = mapped_column(Text)
    derived_metrics: Mapped[str | None] = mapped_column(Text)
    commercial_reproducibility: Mapped[str] = mapped_column(String(80), nullable=False)
    settlement_reproducibility: Mapped[str] = mapped_column(String(80), nullable=False)
    grain: Mapped[str] = mapped_column(String(255), nullable=False)
    history: Mapped[str | None] = mapped_column(Text)
    freshness: Mapped[str | None] = mapped_column(String(80))
    methodology_version: Mapped[str] = mapped_column(String(32), nullable=False, default="0.1.0")
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unvalidated")
    known_limitations: Mapped[str] = mapped_column(Text, nullable=False)
    prohibited_claims: Mapped[str] = mapped_column(Text, nullable=False)
    commercial_priority: Mapped[int] = mapped_column(Integer, nullable=False)
    commercial_exposed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    claim_types: Mapped[str] = mapped_column(String(120), nullable=False, default="DESCRIPTIVE,COMPARATIVE")
    missing_sources: Mapped[str | None] = mapped_column(Text)
    existing_coverage: Mapped[str | None] = mapped_column(Text)
    lifecycle: Mapped[str] = mapped_column(String(40), nullable=False, default="DATA_CONTRACTED")
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False, default="OPEN")
    commercial_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    api_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    download_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    catalogue_family: Mapped[str | None] = mapped_column(String(120))
    customer_problem: Mapped[str | None] = mapped_column(Text)
    intended_users: Mapped[str | None] = mapped_column(Text)


class ImplementationBacklogItem(TimestampMixin, Base):
    __tablename__ = "gov_implementation_backlog"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    backlog_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    commercial_priority: Mapped[int] = mapped_column(Integer, nullable=False)
    product: Mapped[str] = mapped_column(String(255), nullable=False)
    canonical_product: Mapped[str] = mapped_column(String(160), nullable=False)
    physical_asset: Mapped[str | None] = mapped_column(String(160))
    source_dataset: Mapped[str] = mapped_column(String(255), nullable=False)
    required_fields: Mapped[str | None] = mapped_column(Text)
    work_type: Mapped[str] = mapped_column(String(40), nullable=False)
    dependencies: Mapped[str | None] = mapped_column(Text)
    acceptance_criteria: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="OPEN")


class FuelMetricApplicability(TimestampMixin, Base):
    __tablename__ = "gov_fuel_metric_applicability"
    __table_args__ = (UniqueConstraint("fuel_type", "metric_family", name="uq_gov_fuel_metric"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fuel_type: Mapped[str] = mapped_column(String(40), nullable=False)
    metric_family: Mapped[str] = mapped_column(String(80), nullable=False)
    applicable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    null_policy: Mapped[str] = mapped_column(String(40), nullable=False, default="NOT_APPLICABLE")
    notes: Mapped[str | None] = mapped_column(Text)


class IntertieSignConvention(TimestampMixin, Base):
    __tablename__ = "gov_intertie_sign_conventions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset: Mapped[str] = mapped_column(String(255), nullable=False)
    positive_flow_meaning: Mapped[str | None] = mapped_column(Text)
    negative_flow_meaning: Mapped[str | None] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="UNVERIFIED")
    notes: Mapped[str] = mapped_column(Text, nullable=False)
