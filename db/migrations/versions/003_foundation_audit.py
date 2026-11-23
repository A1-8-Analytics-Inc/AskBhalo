"""Post-Increment-02 foundation audit — reconciliation, completeness, health.

Revision ID: 003_foundation_audit
Revises: 002_increment_02
Create Date: 2026-08-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from data_platform.models import Base

revision = "003_foundation_audit"
down_revision = "002_increment_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("src_datasets", sa.Column("reporting_frequency", sa.String(length=80), nullable=True))
    op.add_column("src_datasets", sa.Column("expected_publication_delay_hours", sa.Float(), nullable=True))
    op.add_column("src_datasets", sa.Column("expected_complete_after_hours", sa.Float(), nullable=True))
    op.add_column("src_datasets", sa.Column("market_timezone", sa.String(length=40), nullable=True))
    op.add_column("src_datasets", sa.Column("reporting_calendar", sa.String(length=80), nullable=True))
    op.add_column("src_datasets", sa.Column("partial_period_policy", sa.String(length=80), nullable=True))
    op.add_column("src_datasets", sa.Column("historical_completeness_policy", sa.String(length=80), nullable=True))
    op.add_column(
        "src_datasets",
        sa.Column("source_health", sa.String(length=40), nullable=False, server_default="unknown"),
    )

    for col in [
        "source_records_discovered",
        "source_records_downloaded",
        "source_records_parsed",
        "source_records_parse_failed",
        "source_records_standardized",
        "source_records_standardization_failed",
        "source_records_quality_rejected",
        "source_records_duplicate",
        "source_records_published",
        "source_records_updated",
        "source_records_unchanged",
    ]:
        op.add_column("src_ingestions", sa.Column(col, sa.Integer(), nullable=True))
    op.add_column("src_ingestions", sa.Column("quality_origin", sa.String(length=20), nullable=True))
    op.add_column("src_ingestions", sa.Column("completeness_state", sa.String(length=40), nullable=True))

    op.add_column(
        "sem_metrics",
        sa.Column("metric_health", sa.String(length=40), nullable=False, server_default="unknown"),
    )
    op.add_column("sem_metrics", sa.Column("last_successful_calculation", sa.DateTime(timezone=True), nullable=True))

    op.add_column("prd_data_products", sa.Column("reporting_frequency", sa.String(length=80), nullable=True))
    op.add_column("prd_data_products", sa.Column("expected_publication_delay_hours", sa.Float(), nullable=True))
    op.add_column("prd_data_products", sa.Column("expected_complete_after_hours", sa.Float(), nullable=True))
    op.add_column("prd_data_products", sa.Column("market_timezone", sa.String(length=40), nullable=True))
    op.add_column("prd_data_products", sa.Column("reporting_calendar", sa.String(length=80), nullable=True))
    op.add_column("prd_data_products", sa.Column("partial_period_policy", sa.String(length=80), nullable=True))
    op.add_column("prd_data_products", sa.Column("historical_completeness_policy", sa.String(length=80), nullable=True))

    op.add_column("prd_curated_assets", sa.Column("reporting_frequency", sa.String(length=80), nullable=True))
    op.add_column("prd_curated_assets", sa.Column("expected_publication_delay_hours", sa.Float(), nullable=True))
    op.add_column("prd_curated_assets", sa.Column("expected_complete_after_hours", sa.Float(), nullable=True))
    op.add_column("prd_curated_assets", sa.Column("market_timezone", sa.String(length=40), nullable=True))
    op.add_column("prd_curated_assets", sa.Column("reporting_calendar", sa.String(length=80), nullable=True))
    op.add_column("prd_curated_assets", sa.Column("partial_period_policy", sa.String(length=80), nullable=True))
    op.add_column("prd_curated_assets", sa.Column("historical_completeness_policy", sa.String(length=80), nullable=True))

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    for table in (
        "dq_health_assessments",
        "dq_record_fates",
        "dq_missing_observations",
        "dq_completeness_assessments",
    ):
        op.execute(sa.text(f"DROP TABLE IF EXISTS {table}"))
    for col in [
        "reporting_frequency",
        "expected_publication_delay_hours",
        "expected_complete_after_hours",
        "market_timezone",
        "reporting_calendar",
        "partial_period_policy",
        "historical_completeness_policy",
    ]:
        op.drop_column("prd_curated_assets", col)
        op.drop_column("prd_data_products", col)
    op.drop_column("sem_metrics", "last_successful_calculation")
    op.drop_column("sem_metrics", "metric_health")
    for col in [
        "source_records_discovered",
        "source_records_downloaded",
        "source_records_parsed",
        "source_records_parse_failed",
        "source_records_standardized",
        "source_records_standardization_failed",
        "source_records_quality_rejected",
        "source_records_duplicate",
        "source_records_published",
        "source_records_updated",
        "source_records_unchanged",
        "quality_origin",
        "completeness_state",
    ]:
        op.drop_column("src_ingestions", col)
    for col in [
        "reporting_frequency",
        "expected_publication_delay_hours",
        "expected_complete_after_hours",
        "market_timezone",
        "reporting_calendar",
        "partial_period_policy",
        "historical_completeness_policy",
        "source_health",
    ]:
        op.drop_column("src_datasets", col)
    _ = bind
