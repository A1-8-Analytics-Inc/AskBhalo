from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data_platform.models.base import Base, TimestampMixin


class Transformation(TimestampMixin, Base):
    __tablename__ = "lin_transformations"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    code_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    origin: Mapped[str] = mapped_column(String(80), nullable=False, default="ASK_BHALO_TRANSFORMATION")


class TransformationRun(Base):
    __tablename__ = "lin_transformation_runs"
    __table_args__ = (
        UniqueConstraint("transformation_id", "source_ingestion_id", name="uq_lin_transform_run"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transformation_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("lin_transformations.id"), nullable=False
    )
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    transformation: Mapped[Transformation] = relationship()


class LineageEdge(Base):
    __tablename__ = "lin_edges"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False, index=True
    )
    from_entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    from_entity_id: Mapped[str] = mapped_column(String(160), nullable=False)
    to_entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    to_entity_id: Mapped[str] = mapped_column(String(160), nullable=False)
    relationship: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
