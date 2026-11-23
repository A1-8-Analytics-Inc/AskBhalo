"""Increment 01 — source registry, curated demand product, quality, lineage.

Revision ID: 001_increment_01
Revises:
Create Date: 2026-08-25
"""

from alembic import op

from data_platform.models import Base

revision = "001_increment_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
