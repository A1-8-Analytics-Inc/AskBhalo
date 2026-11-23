from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base


class StandardizedIesoDemandHourly(Base):
    """Source-specific standardized zone. Not a consumer contract."""

    __tablename__ = "std_ieso_demand_hourly"
    __table_args__ = (
        UniqueConstraint(
            "source_dataset_id",
            "market_date",
            "hour_ending",
            name="uq_std_ieso_demand_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    ontario_demand_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_demand_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_start_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(32), nullable=False)
    source_row_number: Mapped[int | None] = mapped_column(Integer)
    source_record_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
