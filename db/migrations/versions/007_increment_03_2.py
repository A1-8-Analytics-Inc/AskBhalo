"""Increment 03.2 — canonical contracts, metric classification, settlement, backlog.

Revision ID: 007_increment_03_2
Revises: 006_increment_04
Create Date: 2026-08-25
"""

from alembic import op
import sqlalchemy as sa

from data_platform.models import Base

revision = "007_increment_03_2"
down_revision = "006_increment_04"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "can_products",
    "can_physical_assets",
    "can_fields",
    "can_source_field_mappings",
    "gov_metric_formulas",
    "gov_settlement_equations",
    "gov_metric_settlement_crosswalk",
    "gov_prohibited_calculations",
    "prd_consumer_products",
    "gov_implementation_backlog",
    "gov_fuel_metric_applicability",
    "gov_intertie_sign_conventions",
    "cur_demand_actual_hourly",
)


def upgrade() -> None:
    for name, col in [
        ("classification", sa.Column("classification", sa.String(length=40), nullable=True)),
        ("formula_version", sa.Column("formula_version", sa.String(length=32), nullable=True)),
        ("null_rule", sa.Column("null_rule", sa.Text(), nullable=True)),
        ("zero_denominator_rule", sa.Column("zero_denominator_rule", sa.String(length=80), nullable=True)),
        ("join_rule", sa.Column("join_rule", sa.Text(), nullable=True)),
        ("allowed_rollups", sa.Column("allowed_rollups", sa.Text(), nullable=True)),
        ("methodology_owner", sa.Column("methodology_owner", sa.String(length=120), nullable=True)),
        ("ieso_published", sa.Column("ieso_published", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("ieso_settlement_equation", sa.Column("ieso_settlement_equation", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("reproducibility_status", sa.Column("reproducibility_status", sa.String(length=80), nullable=True)),
        ("settlement_reproducibility", sa.Column("settlement_reproducibility", sa.String(length=80), nullable=True)),
        ("population_scope", sa.Column("population_scope", sa.String(length=255), nullable=True)),
        ("native_grain", sa.Column("native_grain", sa.String(length=80), nullable=True)),
        ("claim_type", sa.Column("claim_type", sa.String(length=40), nullable=True)),
        ("canonical_product_slug", sa.Column("canonical_product_slug", sa.String(length=160), nullable=True)),
        ("lifecycle_status", sa.Column("lifecycle_status", sa.String(length=40), nullable=False, server_default="ACTIVE")),
    ]:
        op.add_column("sem_metrics", col)
    tables = [Base.metadata.tables[name] for name in NEW_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables)


def downgrade() -> None:
    for name in reversed(NEW_TABLES):
        op.drop_table(name)
    for col in [
        "lifecycle_status",
        "canonical_product_slug",
        "claim_type",
        "native_grain",
        "population_scope",
        "settlement_reproducibility",
        "reproducibility_status",
        "ieso_settlement_equation",
        "ieso_published",
        "methodology_owner",
        "allowed_rollups",
        "join_rule",
        "zero_denominator_rule",
        "null_rule",
        "formula_version",
        "classification",
    ]:
        op.drop_column("sem_metrics", col)
