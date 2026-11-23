"""Increment 02.1 — product semantics: maturity, coverage, dependency activation.

Revision ID: 004_increment_02_1
Revises: 003_foundation_audit
Create Date: 2026-08-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from data_platform.models import Base

revision = "004_increment_02_1"
down_revision = "003_foundation_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "prd_data_products",
        sa.Column("product_maturity", sa.String(length=40), nullable=False, server_default="DRAFT"),
    )
    op.add_column(
        "prd_data_products",
        sa.Column("product_coverage", sa.String(length=40), nullable=False, server_default="MINIMAL"),
    )
    op.add_column("prd_data_products", sa.Column("product_family_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("prd_data_products", sa.Column("current_release_scope", sa.Text(), nullable=True))

    op.add_column(
        "prd_data_product_sources",
        sa.Column("dependency_lifecycle", sa.String(length=40), nullable=False, server_default="ACTIVE"),
    )
    op.add_column(
        "prd_data_product_sources",
        sa.Column("required_for_current_release", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "prd_data_product_sources",
        sa.Column("relationship_kind", sa.String(length=40), nullable=False, server_default="DEPENDENCY"),
    )
    op.add_column("prd_data_product_sources", sa.Column("notes", sa.Text(), nullable=True))

    op.add_column(
        "prd_data_product_metrics",
        sa.Column("in_current_release", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    op.add_column(
        "prd_curated_assets",
        sa.Column("lifecycle", sa.String(length=40), nullable=False, server_default="PLANNED"),
    )
    op.add_column(
        "prd_curated_assets",
        sa.Column("in_current_contract", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    op.add_column(
        "prd_coverage_matrix",
        sa.Column("dependency_lifecycle", sa.String(length=40), nullable=False, server_default="PLANNED"),
    )
    op.add_column(
        "prd_coverage_matrix",
        sa.Column("required_for_current_release", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "prd_coverage_matrix",
        sa.Column("relationship_kind", sa.String(length=40), nullable=False, server_default="DEPENDENCY"),
    )

    op.execute(
        """
        UPDATE prd_curated_assets
        SET lifecycle = 'ACTIVE', in_current_contract = true
        WHERE status = 'published'
        """
    )
    op.execute(
        """
        UPDATE prd_curated_assets
        SET lifecycle = 'PLANNED', in_current_contract = false, health_status = 'unknown'
        WHERE status = 'planned'
        """
    )
    op.execute(
        """
        UPDATE prd_data_product_sources AS link
        SET dependency_lifecycle = 'ACTIVE',
            required_for_current_release = true,
            relationship_kind = 'DEPENDENCY'
        FROM src_datasets AS ds
        WHERE link.source_dataset_id = ds.id
          AND ds.slug = 'hourly_ontario_market_demand'
        """
    )
    op.execute(
        """
        UPDATE prd_data_product_sources AS link
        SET dependency_lifecycle = 'PLANNED',
            required_for_current_release = false
        FROM src_datasets AS ds
        WHERE link.source_dataset_id = ds.id
          AND ds.slug <> 'hourly_ontario_market_demand'
        """
    )
    op.execute(
        """
        UPDATE prd_data_products
        SET product_maturity = 'BETA',
            product_coverage = 'BASELINE',
            product_status = 'beta',
            product_health = CASE
                WHEN product_health = 'partial' THEN 'unknown'
                ELSE product_health
            END
        WHERE slug = 'energy.ontario.electricity_demand'
        """
    )

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    op.create_foreign_key(
        "fk_prd_data_products_family",
        "prd_data_products",
        "prd_product_families",
        ["product_family_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_prd_data_products_family", "prd_data_products", type_="foreignkey")
    for table in ("prd_product_family_members", "prd_product_families", "prd_domains"):
        op.drop_table(table)
    op.drop_column("prd_coverage_matrix", "relationship_kind")
    op.drop_column("prd_coverage_matrix", "required_for_current_release")
    op.drop_column("prd_coverage_matrix", "dependency_lifecycle")
    op.drop_column("prd_curated_assets", "in_current_contract")
    op.drop_column("prd_curated_assets", "lifecycle")
    op.drop_column("prd_data_product_metrics", "in_current_release")
    op.drop_column("prd_data_product_sources", "notes")
    op.drop_column("prd_data_product_sources", "relationship_kind")
    op.drop_column("prd_data_product_sources", "required_for_current_release")
    op.drop_column("prd_data_product_sources", "dependency_lifecycle")
    op.drop_column("prd_data_products", "current_release_scope")
    op.drop_column("prd_data_products", "product_family_id")
    op.drop_column("prd_data_products", "product_coverage")
    op.drop_column("prd_data_products", "product_maturity")
