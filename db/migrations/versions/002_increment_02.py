"""Increment 02 — IESO source catalog and semantic registry.

Revision ID: 002_increment_02
Revises: 001_increment_01
Create Date: 2026-08-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from data_platform.models import Base

revision = "002_increment_02"
down_revision = "001_increment_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("src_datasets", sa.Column("source_category_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("src_datasets", sa.Column("canonical_source_name", sa.String(length=255), nullable=True))
    op.add_column("src_datasets", sa.Column("report_description_url", sa.String(length=1000), nullable=True))
    op.add_column("src_datasets", sa.Column("public_report_base_url", sa.String(length=1000), nullable=True))
    op.add_column("src_datasets", sa.Column("source_status", sa.String(length=40), nullable=False, server_default="unknown"))
    op.add_column("src_datasets", sa.Column("report_frequency", sa.String(length=80), nullable=False, server_default="unknown"))
    op.add_column("src_datasets", sa.Column("data_grain", sa.String(length=160), nullable=False, server_default="unknown"))
    op.add_column("src_datasets", sa.Column("market_context", sa.String(length=120), nullable=True))
    op.add_column("src_datasets", sa.Column("historical_data_available", sa.Boolean(), nullable=True))
    op.add_column("src_datasets", sa.Column("historical_source_reference", sa.Text(), nullable=True))
    op.add_column("src_datasets", sa.Column("catalog_first_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("src_datasets", sa.Column("catalog_last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("src_datasets", sa.Column("last_catalog_change_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("src_datasets", sa.Column("productization_status", sa.String(length=40), nullable=False, server_default="discovered"))
    op.add_column("src_datasets", sa.Column("commercial_relevance_score", sa.Float(), nullable=True))
    op.add_column("src_datasets", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("src_datasets", sa.Column("catalog_fingerprint", sa.String(length=64), nullable=True))
    op.add_column("src_datasets", sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("src_datasets", sa.Column("parent_dataset_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("src_datasets", sa.Column("identity_key", sa.String(length=255), nullable=True))
    op.create_index("ix_src_datasets_identity_key", "src_datasets", ["identity_key"])

    for col, spec in [
        ("metric_name", sa.String(255)),
        ("business_definition", sa.Text()),
        ("technical_definition", sa.Text()),
        ("subdomain", sa.String(80)),
        ("aggregation_type", sa.String(80)),
        ("time_grain", sa.String(80)),
        ("geographic_grain", sa.String(80)),
        ("calculation_type", sa.String(40)),
        ("formula", sa.Text()),
        ("steward", sa.String(120)),
        ("quality_status", sa.String(40)),
        ("effective_from", sa.String(20)),
        ("effective_to", sa.String(20)),
        ("known_limitations", sa.Text()),
        ("api_endpoint", sa.String(255)),
    ]:
        op.add_column("sem_metrics", sa.Column(col, spec, nullable=True))
    op.add_column("sem_metrics", sa.Column("source_metric", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column("sem_metrics", sa.Column("derived_metric", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("sem_metrics", sa.Column("certification_status", sa.String(40), nullable=False, server_default="validated"))
    op.add_column("sem_metrics", sa.Column("version", sa.String(32), nullable=False, server_default="1.0.0"))

    op.add_column("prd_data_products", sa.Column("composition_status", sa.String(40), nullable=False, server_default="composed"))
    op.add_column("prd_data_products", sa.Column("product_health", sa.String(40), nullable=False, server_default="partial"))

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    op.create_foreign_key(
        "fk_src_datasets_source_category_id_src_categories",
        "src_datasets",
        "src_categories",
        ["source_category_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_src_datasets_parent_dataset_id_src_datasets",
        "src_datasets",
        "src_datasets",
        ["parent_dataset_id"],
        ["id"],
    )


def downgrade() -> None:
    raise RuntimeError("Increment 02 downgrade is not supported.")
