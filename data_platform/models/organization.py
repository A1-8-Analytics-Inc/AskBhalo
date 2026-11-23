"""Ontario utility master, aliases, resolution, rate class, and service territory."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data_platform.models.base import Base, TimestampMixin


class Organization(TimestampMixin, Base):
    """Canonical organization. Not OEB-only; OEB is the first identity source."""

    __tablename__ = "ref_organizations"
    __table_args__ = (UniqueConstraint("canonical_id", name="uq_ref_organizations_canonical_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    canonical_id: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    operating_name: Mapped[str | None] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    organization_type: Mapped[str] = mapped_column(String(80), nullable=False)
    energy_type: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    regulatory_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    oeb_identifier: Mapped[str | None] = mapped_column(String(80))
    licence_identifier: Mapped[str | None] = mapped_column(String(80))
    website: Mapped[str | None] = mapped_column(String(500))
    active_from: Mapped[str | None] = mapped_column(String(20))
    active_to: Mapped[str | None] = mapped_column(String(20))
    current_status: Mapped[str] = mapped_column(String(40), nullable=False, default="ACTIVE")
    successor_organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_organizations.id")
    )
    predecessor_organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_organizations.id")
    )
    notes: Mapped[str | None] = mapped_column(Text)

    aliases: Mapped[list[OrganizationAlias]] = relationship(
        back_populates="organization",
        foreign_keys="OrganizationAlias.organization_id",
    )


class OrganizationAlias(TimestampMixin, Base):
    __tablename__ = "ref_organization_aliases"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "alias",
            "alias_type",
            "source_publisher",
            name="uq_ref_org_alias",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_organizations.id"), nullable=False, index=True
    )
    alias: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    alias_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_publisher: Mapped[str | None] = mapped_column(String(80))
    source_dataset: Mapped[str | None] = mapped_column(String(160))
    valid_from: Mapped[str | None] = mapped_column(String(20))
    valid_to: Mapped[str | None] = mapped_column(String(20))
    confidence: Mapped[str] = mapped_column(String(40), nullable=False, default="high")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")

    organization: Mapped[Organization] = relationship(back_populates="aliases", foreign_keys=[organization_id])


class OrganizationRelationship(TimestampMixin, Base):
    """Effective-dated successor, merger, and territory-transfer edges."""

    __tablename__ = "ref_organization_relationships"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    from_organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_organizations.id"), nullable=False, index=True
    )
    to_organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_organizations.id"), nullable=False, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(80), nullable=False)
    effective_from: Mapped[str | None] = mapped_column(String(20))
    effective_to: Mapped[str | None] = mapped_column(String(20))
    source_publisher: Mapped[str | None] = mapped_column(String(80))
    source_dataset: Mapped[str | None] = mapped_column(String(160))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")


class OrganizationResolution(TimestampMixin, Base):
    """Reviewable mapping from a source utility name to a canonical organization."""

    __tablename__ = "ref_organization_resolutions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_value: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_value: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_publisher: Mapped[str] = mapped_column(String(80), nullable=False)
    source_dataset: Mapped[str | None] = mapped_column(String(160))
    suggested_organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_organizations.id")
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="UNMATCHED", index=True)
    confidence: Mapped[str] = mapped_column(String(40), nullable=False, default="none")
    evidence: Mapped[str | None] = mapped_column(Text)
    reviewer_notes: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deferred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class RateClass(TimestampMixin, Base):
    __tablename__ = "ref_rate_classes"
    __table_args__ = (UniqueConstraint("canonical_id", name="uq_ref_rate_classes_canonical_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    canonical_id: Mapped[str] = mapped_column(String(160), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    energy_type: Mapped[str] = mapped_column(String(40), nullable=False, default="electricity")
    customer_segment: Mapped[str | None] = mapped_column(String(80))
    demand_threshold: Mapped[str | None] = mapped_column(String(80))
    unit_context: Mapped[str | None] = mapped_column(String(80))
    source_definition: Mapped[str | None] = mapped_column(Text)
    confidentiality_omission: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active_from: Mapped[str | None] = mapped_column(String(20))
    active_to: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")


class ServiceTerritory(TimestampMixin, Base):
    """Organization SERVES a territory that may OVERLAP geographies. Geometry ingest is optional."""

    __tablename__ = "ref_service_territories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_organizations.id")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    energy_type: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    geography_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id")
    )
    source_dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id")
    )
    source_version: Mapped[str | None] = mapped_column(String(80))
    geometry_version: Mapped[str | None] = mapped_column(String(80))
    geometry_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    effective_from: Mapped[str | None] = mapped_column(String(20))
    effective_to: Mapped[str | None] = mapped_column(String(20))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="current")


class DatasetFile(TimestampMixin, Base):
    """Current and archival publisher files. A later annual file is not a duplicate of an older one."""

    __tablename__ = "src_dataset_files"
    __table_args__ = (UniqueConstraint("source_dataset_id", "url", name="uq_src_dataset_file_url"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    file_role: Mapped[str] = mapped_column(String(40), nullable=False, default="CURRENT")
    url: Mapped[str] = mapped_column(String(2000), nullable=False)
    file_type: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    label: Mapped[str | None] = mapped_column(String(255))
    publication_date: Mapped[str | None] = mapped_column(String(80))
    revision_date: Mapped[str | None] = mapped_column(String(80))
    publication_version: Mapped[str | None] = mapped_column(String(80))
    supersedes: Mapped[str | None] = mapped_column(String(2000))
    correction_notice: Mapped[str | None] = mapped_column(Text)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PublisherTransformation(TimestampMixin, Base):
    """Upstream transformation applied by the publisher before Ask Bhalo sees the file."""

    __tablename__ = "src_publisher_transformations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publisher_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_publishers.id"), nullable=False, index=True
    )
    source_dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id")
    )
    origin: Mapped[str] = mapped_column(String(80), nullable=False, default="SOURCE_PUBLISHER_TRANSFORMATION")
    transformation_kind: Mapped[str] = mapped_column(String(80), nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    source_page_url: Mapped[str | None] = mapped_column(String(1000))
    lineage_transformation_id: Mapped[str | None] = mapped_column(
        String(80), ForeignKey("lin_transformations.id")
    )


class SourceValueSemantics(TimestampMixin, Base):
    """How published values (especially zeros) should be interpreted."""

    __tablename__ = "src_value_semantics"
    __table_args__ = (
        UniqueConstraint(
            "source_dataset_id",
            "source_field_name",
            "status",
            name="uq_src_value_semantics",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False, index=True
    )
    source_field_name: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    applies_to: Mapped[str] = mapped_column(String(40), nullable=False, default="zero_values")
    notes: Mapped[str | None] = mapped_column(Text)


class MetricCrossComparability(TimestampMixin, Base):
    """Cross-publisher (or cross-metric) comparability. Distinct from forecast-vs-actual rows."""

    __tablename__ = "sem_metric_cross_comparability"
    __table_args__ = (
        UniqueConstraint("left_metric_id", "right_metric_id", name="uq_sem_metric_cross_comparability"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    left_metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False
    )
    right_metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sem_metrics.id"), nullable=False
    )
    comparability_status: Mapped[str] = mapped_column(String(40), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    transformation_certified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_authority: Mapped[str | None] = mapped_column(String(160))


class ProductOpportunity(TimestampMixin, Base):
    """Internal product-discovery record. Not a released commercial product."""

    __tablename__ = "prd_product_opportunities"
    __table_args__ = (UniqueConstraint("planned_slug", name="uq_prd_product_opportunity_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    planned_slug: Mapped[str] = mapped_column(String(160), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="DISCOVERY")
    family_slug: Mapped[str | None] = mapped_column(String(160))
    source_cluster: Mapped[str | None] = mapped_column(Text)
    customer_jobs: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    commercial_exposed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    score: Mapped[float | None] = mapped_column(Float)
