"""Increment 03.4 Track B1 — transmission, interties, TRA, tariff peak.

Revision ID: 010_increment_03_4
Revises: 009_increment_03_3
Create Date: 2026-08-26
"""

from alembic import op

from data_platform.models import Base

revision = "010_increment_03_4"
down_revision = "009_increment_03_3"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "ref_transmission_interfaces",
    "ref_interties",
    "std_ieso_tx_limit_interface",
    "cur_transmission_outage_capacity_impact",
    "std_ieso_intertie_schedule_hourly",
    "std_ieso_intertie_flow_5min",
    "std_ieso_intertie_limit",
    "std_ieso_tra_auction_result",
    "std_ieso_tra_ttc",
    "std_ieso_da_intertie_lmp",
    "std_ieso_ttdc_hourly",
    "cur_transmission_tariff_peak_hourly",
    "ops_track_b1_backfill_progress",
)


def upgrade() -> None:
    import data_platform.models.track_b1  # noqa: F401 — register metadata

    tables = [Base.metadata.tables[name] for name in NEW_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables)


def downgrade() -> None:
    for name in reversed(NEW_TABLES):
        op.drop_table(name)
