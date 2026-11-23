"""Increment 05 OEB Wave 1 — governed distributor commercial products.

Revision ID: 011_increment_05
Revises: 010_increment_03_4
Create Date: 2026-08-27
"""

from alembic import op

from data_platform.models import Base

revision = "011_increment_05"
down_revision = "010_increment_03_4"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "std_oeb_rrr_observation",
    "cur_oeb_distributor_profile",
    "cur_oeb_customer_connection",
    "cur_oeb_demand_consumption",
    "cur_oeb_reliability",
    "cur_oeb_service_quality",
    "cur_oeb_benchmark",
    "ops_oeb_backfill_progress",
)


def upgrade() -> None:
    import data_platform.models.oeb  # noqa: F401 — register metadata

    tables = [Base.metadata.tables[name] for name in NEW_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables)


def downgrade() -> None:
    for name in reversed(NEW_TABLES):
        op.drop_table(name)
