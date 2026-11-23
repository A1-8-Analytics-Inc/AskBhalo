"""Patch 04.1 — commercial product lifecycle and availability flags.

Revision ID: 008_patch_04_1
Revises: 007_increment_03_2
Create Date: 2026-08-26
"""

from alembic import op
import sqlalchemy as sa

revision = "008_patch_04_1"
down_revision = "007_increment_03_2"
branch_labels = None
depends_on = None

CONSUMER_COLUMNS = (
    ("lifecycle", sa.Column("lifecycle", sa.String(length=40), nullable=False, server_default="DATA_CONTRACTED")),
    ("delivery_status", sa.Column("delivery_status", sa.String(length=40), nullable=False, server_default="OPEN")),
    ("commercial_visible", sa.Column("commercial_visible", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("data_available", sa.Column("data_available", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("api_available", sa.Column("api_available", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("download_available", sa.Column("download_available", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("catalogue_family", sa.Column("catalogue_family", sa.String(length=120), nullable=True)),
    ("customer_problem", sa.Column("customer_problem", sa.Text(), nullable=True)),
    ("intended_users", sa.Column("intended_users", sa.Text(), nullable=True)),
)

DATA_PRODUCT_COLUMNS = (
    ("lifecycle", sa.Column("lifecycle", sa.String(length=40), nullable=False, server_default="DISCOVERY")),
    ("delivery_status", sa.Column("delivery_status", sa.String(length=40), nullable=False, server_default="OPEN")),
    ("commercial_visible", sa.Column("commercial_visible", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("data_available", sa.Column("data_available", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("api_available", sa.Column("api_available", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("download_available", sa.Column("download_available", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("catalogue_family", sa.Column("catalogue_family", sa.String(length=120), nullable=True)),
    ("customer_problem", sa.Column("customer_problem", sa.Text(), nullable=True)),
    ("intended_users", sa.Column("intended_users", sa.Text(), nullable=True)),
)


def upgrade() -> None:
    for _, column in CONSUMER_COLUMNS:
        op.add_column("prd_consumer_products", column)
    for _, column in DATA_PRODUCT_COLUMNS:
        op.add_column("prd_data_products", column)

    op.execute(
        """
        UPDATE prd_consumer_products
        SET lifecycle = 'DATA_CONTRACTED',
            commercial_visible = TRUE,
            data_available = FALSE,
            api_available = FALSE,
            download_available = FALSE,
            commercial_exposed = TRUE,
            delivery_status = CASE WHEN status = 'BLOCKED' THEN 'BLOCKED' ELSE 'OPEN' END,
            catalogue_family = CASE
                WHEN product_code BETWEEN 1 AND 6 THEN 'Demand & Adequacy'
                WHEN product_code BETWEEN 7 AND 14 THEN 'Generation & Renewables'
                WHEN product_code BETWEEN 15 AND 22 THEN 'Prices, Congestion & Virtual Trading'
                WHEN product_code BETWEEN 23 AND 26 THEN 'LFDA & Operating Reserve'
                ELSE 'Interties, Transmission & Transmission Rights'
            END
        """
    )
    op.execute(
        """
        UPDATE prd_data_products
        SET lifecycle = 'BETA',
            delivery_status = 'OPEN',
            commercial_visible = TRUE,
            data_available = TRUE,
            api_available = TRUE,
            download_available = TRUE,
            catalogue_family = 'Demand & Adequacy',
            customer_problem = 'Need a governed hourly series of Ontario and market electricity demand that analysts and applications can reuse without reconstructing IESO reports.',
            intended_users = 'Analysts, data scientists, and applications that need governed hourly Ontario and market demand.'
        WHERE slug = 'energy.ontario.electricity_demand'
        """
    )


def downgrade() -> None:
    for name, _ in reversed(DATA_PRODUCT_COLUMNS):
        op.drop_column("prd_data_products", name)
    for name, _ in reversed(CONSUMER_COLUMNS):
        op.drop_column("prd_consumer_products", name)
    op.execute("UPDATE prd_consumer_products SET commercial_exposed = FALSE")
