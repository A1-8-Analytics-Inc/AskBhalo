from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base


class CuratedElectricityDemandHourly(Base):
    """Consumer-facing Ontario electricity demand product (hourly grain)."""

    __tablename__ = "cur_energy_electricity_demand_hourly"
    __table_args__ = (
        UniqueConstraint(
            "geography_id",
            "market_date",
            "hour_ending",
            name="uq_cur_demand_hourly_grain",
        ),
    )

    observation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    jurisdiction_code: Mapped[str] = mapped_column(String(16), nullable=False)
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False, index=True
    )
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_start_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end_local: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_start_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    interval_end_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(32), nullable=False)
    ontario_demand_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_demand_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False
    )
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False
    )
    source_record_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    data_product_version: Mapped[str] = mapped_column(String(32), nullable=False)
    quality_status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedElectricityDemandDaily(Base):
    __tablename__ = "cur_energy_electricity_demand_daily"
    __table_args__ = (
        UniqueConstraint("geography_id", "market_date", name="uq_cur_demand_daily_grain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_count: Mapped[int] = mapped_column(Integer, nullable=False)
    ontario_demand_avg_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_demand_peak_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_demand_min_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_energy_mwh: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    ontario_peak_hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    market_demand_avg_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_demand_peak_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_demand_min_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_energy_mwh: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    data_product_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedElectricityDemandMonthly(Base):
    __tablename__ = "cur_energy_electricity_demand_monthly"
    __table_args__ = (
        UniqueConstraint("geography_id", "year", "month", name="uq_cur_demand_monthly_grain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    hour_count: Mapped[int] = mapped_column(Integer, nullable=False)
    ontario_demand_avg_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_demand_peak_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_demand_min_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_energy_mwh: Mapped[float] = mapped_column(Numeric(16, 3), nullable=False)
    market_demand_avg_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_demand_peak_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_demand_min_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    market_energy_mwh: Mapped[float] = mapped_column(Numeric(16, 3), nullable=False)
    ontario_peak_yoy_change_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    ontario_avg_yoy_change_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    data_product_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedElectricityDemandAnnual(Base):
    __tablename__ = "cur_energy_electricity_demand_annual"
    __table_args__ = (UniqueConstraint("geography_id", "year", name="uq_cur_demand_annual_grain"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    geography_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ref_geographies.id"), nullable=False
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    hour_count: Mapped[int] = mapped_column(Integer, nullable=False)
    ontario_demand_avg_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_demand_peak_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_demand_min_mw: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    ontario_energy_mwh: Mapped[float] = mapped_column(Numeric(18, 3), nullable=False)
    ontario_peak_yoy_change_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    ontario_avg_yoy_change_mw: Mapped[float | None] = mapped_column(Numeric(12, 3))
    ontario_avg_yoy_change_pct: Mapped[float | None] = mapped_column(Numeric(8, 4))
    data_product_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
