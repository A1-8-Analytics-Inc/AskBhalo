from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data_platform.models.base import Base, TimestampMixin


class Geography(TimestampMixin, Base):
    """Canonical geography reference. Identifier scheme is documented in ADR-006."""

    __tablename__ = "ref_geographies"
    __table_args__ = (UniqueConstraint("bhalo_id", name="uq_ref_geographies_bhalo_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bhalo_id: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    geo_type: Mapped[str] = mapped_column(String(80), nullable=False)
    iso_code: Mapped[str | None] = mapped_column(String(16))
    jurisdiction_code: Mapped[str] = mapped_column(String(16), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id")
    )
    description: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    parent: Mapped[Geography | None] = relationship(remote_side="Geography.id")
