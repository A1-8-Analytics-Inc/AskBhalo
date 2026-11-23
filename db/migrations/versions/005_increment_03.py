"""Increment 03 — ephemeral IESO capture, forecast model, comparability, entitlements.

Revision ID: 005_increment_03
Revises: 004_increment_02_1
Create Date: 2026-08-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from data_platform.models import Base

revision = "005_increment_03"
down_revision = "004_increment_02_1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "src_datasets",
        sa.Column("source_retention_type", sa.String(length=40), nullable=False, server_default="UNKNOWN"),
    )
    op.add_column("src_datasets", sa.Column("source_class", sa.String(length=40), nullable=True))
    op.add_column("src_datasets", sa.Column("published_retention_days", sa.Integer(), nullable=True))
    op.add_column("src_datasets", sa.Column("archive_available", sa.Boolean(), nullable=True))
    op.add_column(
        "src_datasets",
        sa.Column("capture_priority", sa.Integer(), nullable=False, server_default="100"),
    )
    op.add_column(
        "src_datasets",
        sa.Column("historical_loss_risk", sa.String(length=40), nullable=False, server_default="UNKNOWN"),
    )
    op.add_column("src_datasets", sa.Column("first_captured_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("src_datasets", sa.Column("last_seen_publicly_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("src_datasets", sa.Column("no_longer_in_public_window_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("src_raw_artifacts", sa.Column("first_captured_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("src_raw_artifacts", sa.Column("last_seen_publicly_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "src_raw_artifacts",
        sa.Column("no_longer_in_public_window_at", sa.DateTime(timezone=True), nullable=True),
    )

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    op.add_column(
        "src_ingestions",
        sa.Column("capture_run_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_src_ingestions_capture_run_id_ops_capture_runs",
        "src_ingestions",
        "ops_capture_runs",
        ["capture_run_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_src_ingestions_capture_run_id_ops_capture_runs", "src_ingestions", type_="foreignkey")
    op.drop_column("src_ingestions", "capture_run_id")
    for table in (
        "cur_forecast_actual_alignment",
        "cur_forecast_observations",
        "cur_energy_realtime_interval",
        "std_ieso_realtime_interval",
        "std_ieso_totals_hourly",
        "sem_metric_comparability",
        "src_report_versions",
        "prd_entitlements",
        "ops_capture_runs",
    ):
        op.drop_table(table)
    op.drop_column("src_raw_artifacts", "no_longer_in_public_window_at")
    op.drop_column("src_raw_artifacts", "last_seen_publicly_at")
    op.drop_column("src_raw_artifacts", "first_captured_at")
    op.drop_column("src_datasets", "no_longer_in_public_window_at")
    op.drop_column("src_datasets", "last_seen_publicly_at")
    op.drop_column("src_datasets", "first_captured_at")
    op.drop_column("src_datasets", "historical_loss_risk")
    op.drop_column("src_datasets", "capture_priority")
    op.drop_column("src_datasets", "archive_available")
    op.drop_column("src_datasets", "published_retention_days")
    op.drop_column("src_datasets", "source_class")
    op.drop_column("src_datasets", "source_retention_type")
