"""Increment 03.3 Track A — Adequacy, FSA, Industrial productization.

Revision ID: 009_increment_03_3
Revises: 008_patch_04_1
Create Date: 2026-08-26
"""

from alembic import op

from data_platform.models import Base

revision = "009_increment_03_3"
down_revision = "008_patch_04_1"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "std_ieso_adequacy_hourly",
    "cur_demand_forecast_hourly_vintage",
    "std_ieso_fsa_hourly",
    "cur_fsa_small_customer_consumption_hourly",
    "std_ieso_industrial_hourly",
    "cur_industrial_load_sector_monthly",
    "ops_track_a_backfill_progress",
)


def upgrade() -> None:
    import data_platform.models.track_a  # noqa: F401 — register metadata

    tables = [Base.metadata.tables[name] for name in NEW_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables)


def downgrade() -> None:
    for name in reversed(NEW_TABLES):
        op.drop_table(name)
