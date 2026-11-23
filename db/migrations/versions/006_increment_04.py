"""Increment 04 — OEB catalog metadata, utility master, semantic signature, opportunities.

Revision ID: 006_increment_04
Revises: 005_increment_03
Create Date: 2026-08-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from data_platform.models import Base

revision = "006_increment_04"
down_revision = "005_increment_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("src_publishers", sa.Column("publisher_type", sa.String(length=80), nullable=True))
    op.add_column("src_publishers", sa.Column("domain", sa.String(length=80), nullable=True))
    op.add_column("src_publishers", sa.Column("open_data_url", sa.String(length=1000), nullable=True))
    op.add_column(
        "src_publishers",
        sa.Column("status", sa.String(length=40), nullable=False, server_default="ACTIVE"),
    )

    for name, col in [
        ("dataset_family", sa.Column("dataset_family", sa.String(length=80), nullable=True)),
        ("regulatory_section", sa.Column("regulatory_section", sa.String(length=80), nullable=True)),
        ("energy_type", sa.Column("energy_type", sa.String(length=40), nullable=True)),
        ("regulated_entity_type", sa.Column("regulated_entity_type", sa.String(length=80), nullable=True)),
        ("subject_area", sa.Column("subject_area", sa.String(length=80), nullable=True)),
        ("current_file_url", sa.Column("current_file_url", sa.String(length=2000), nullable=True)),
        ("archive_count", sa.Column("archive_count", sa.Integer(), nullable=True)),
        ("historical_start_year", sa.Column("historical_start_year", sa.String(length=20), nullable=True)),
        ("last_publisher_update", sa.Column("last_publisher_update", sa.String(length=80), nullable=True)),
        ("access_level", sa.Column("access_level", sa.String(length=80), nullable=True)),
        ("catalog_change_status", sa.Column("catalog_change_status", sa.String(length=40), nullable=True)),
        (
            "profiling_status",
            sa.Column("profiling_status", sa.String(length=40), nullable=False, server_default="not_profiled"),
        ),
        ("commercial_relevance", sa.Column("commercial_relevance", sa.String(length=40), nullable=True)),
        ("publication_date", sa.Column("publication_date", sa.String(length=80), nullable=True)),
        ("revision_date", sa.Column("revision_date", sa.String(length=80), nullable=True)),
        ("publication_version", sa.Column("publication_version", sa.String(length=80), nullable=True)),
        ("supersedes", sa.Column("supersedes", sa.String(length=2000), nullable=True)),
        ("correction_notice", sa.Column("correction_notice", sa.Text(), nullable=True)),
        ("licence", sa.Column("licence", sa.String(length=255), nullable=True)),
    ]:
        op.add_column("src_datasets", col)

    for name, col in [
        ("customer_value", sa.Column("customer_value", sa.Float(), nullable=True)),
        ("cross_publisher_value", sa.Column("cross_publisher_value", sa.Float(), nullable=True)),
        ("utility_entity_value", sa.Column("utility_entity_value", sa.Float(), nullable=True)),
        ("metric_richness", sa.Column("metric_richness", sa.Float(), nullable=True)),
        ("geographic_value", sa.Column("geographic_value", sa.Float(), nullable=True)),
        ("reference_data_value", sa.Column("reference_data_value", sa.Float(), nullable=True)),
        ("schema_complexity", sa.Column("schema_complexity", sa.Float(), nullable=True)),
        ("data_quality_risk", sa.Column("data_quality_risk", sa.Float(), nullable=True)),
    ]:
        op.add_column("src_prioritization", col)

    op.add_column("sem_data_elements", sa.Column("zero_semantics", sa.String(length=40), nullable=True))
    op.add_column("sem_metrics", sa.Column("entity_scope", sa.String(length=160), nullable=True))
    op.add_column("sem_metrics", sa.Column("geographic_scope", sa.String(length=160), nullable=True))
    op.add_column("sem_metrics", sa.Column("customer_scope", sa.String(length=160), nullable=True))
    op.add_column("sem_metrics", sa.Column("rate_class_scope", sa.String(length=160), nullable=True))
    op.add_column("sem_metrics", sa.Column("system_boundary", sa.String(length=255), nullable=True))
    op.add_column("sem_metrics", sa.Column("gross_net_context", sa.String(length=80), nullable=True))
    op.add_column("sem_metrics", sa.Column("embedded_generation_context", sa.String(length=80), nullable=True))
    op.add_column("sem_metrics", sa.Column("publisher_slug", sa.String(length=80), nullable=True))
    op.add_column(
        "sem_metrics",
        sa.Column("publisher_imputed_zeros", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "sem_metrics",
        sa.Column("suitable_for_utility_benchmarking", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "sem_metrics",
        sa.Column("joinable_via_utility_master", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "lin_transformations",
        sa.Column("origin", sa.String(length=80), nullable=False, server_default="ASK_BHALO_TRANSFORMATION"),
    )

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    for table in [
        "prd_product_opportunities",
        "sem_metric_cross_comparability",
        "src_value_semantics",
        "src_publisher_transformations",
        "src_dataset_files",
        "ref_service_territories",
        "ref_rate_classes",
        "ref_organization_resolutions",
        "ref_organization_relationships",
        "ref_organization_aliases",
        "ref_organizations",
    ]:
        op.drop_table(table)
    op.drop_column("lin_transformations", "origin")
    for col in [
        "joinable_via_utility_master",
        "suitable_for_utility_benchmarking",
        "publisher_imputed_zeros",
        "publisher_slug",
        "embedded_generation_context",
        "gross_net_context",
        "system_boundary",
        "rate_class_scope",
        "customer_scope",
        "geographic_scope",
        "entity_scope",
    ]:
        op.drop_column("sem_metrics", col)
    op.drop_column("sem_data_elements", "zero_semantics")
    for col in [
        "data_quality_risk",
        "schema_complexity",
        "reference_data_value",
        "geographic_value",
        "metric_richness",
        "utility_entity_value",
        "cross_publisher_value",
        "customer_value",
    ]:
        op.drop_column("src_prioritization", col)
    for col in [
        "licence",
        "correction_notice",
        "supersedes",
        "publication_version",
        "revision_date",
        "publication_date",
        "commercial_relevance",
        "profiling_status",
        "catalog_change_status",
        "access_level",
        "last_publisher_update",
        "historical_start_year",
        "archive_count",
        "current_file_url",
        "subject_area",
        "regulated_entity_type",
        "energy_type",
        "regulatory_section",
        "dataset_family",
    ]:
        op.drop_column("src_datasets", col)
    for col in ["status", "open_data_url", "domain", "publisher_type"]:
        op.drop_column("src_publishers", col)
