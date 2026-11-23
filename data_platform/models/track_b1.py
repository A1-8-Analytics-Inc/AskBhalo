"""Increment 03.4 Track B1 physical tables: transmission, interties, TRA, tariff peak."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from data_platform.models.base import Base, TimestampMixin


class RefTransmissionInterface(TimestampMixin, Base):
    __tablename__ = "ref_transmission_interfaces"
    __table_args__ = (UniqueConstraint("interface_name", name="uq_ref_transmission_interface_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    interface_name: Mapped[str] = mapped_column(String(255), nullable=False)
    interface_code: Mapped[str | None] = mapped_column(String(80))
    transmission_facility: Mapped[str | None] = mapped_column(String(80))
    identity_status: Mapped[str] = mapped_column(String(40), nullable=False, default="PUBLISHED_EXACT")


class RefIntertie(TimestampMixin, Base):
    __tablename__ = "ref_interties"
    __table_args__ = (UniqueConstraint("source_family", "source_intertie_name", name="uq_ref_intertie_source_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    intertie_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    intertie_zone: Mapped[str | None] = mapped_column(String(80))
    neighboring_control_area: Mapped[str | None] = mapped_column(String(80))
    source_family: Mapped[str] = mapped_column(String(80), nullable=False)
    source_intertie_name: Mapped[str] = mapped_column(String(160), nullable=False)
    mapping_status: Mapped[str] = mapped_column(String(40), nullable=False, default="UNMAPPED")


class StandardizedIesoTxLimitInterface(Base):
    __tablename__ = "std_ieso_tx_limit_interface"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "interface_name",
            "start_date",
            "end_date",
            "issue_date",
            name="uq_std_ieso_tx_limit_interface_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    source_family: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    outage_horizon: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    date_range_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    date_range_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    transmission_facility: Mapped[str | None] = mapped_column(String(80))
    interface_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    interface_code: Mapped[str | None] = mapped_column(String(80))
    issue_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    operating_limit_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    comments: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedTransmissionOutageCapacityImpact(Base):
    """Product 28 native grain: interface × outage vintage × effective window."""

    __tablename__ = "cur_transmission_outage_capacity_impact"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "interface_name",
            "start_date",
            "end_date",
            "outage_horizon",
            name="uq_cur_tx_outage_capacity_impact_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    interface_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    interface_code: Mapped[str | None] = mapped_column(String(80))
    transmission_facility: Mapped[str | None] = mapped_column(String(80))
    outage_horizon: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issue_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comments: Mapped[str | None] = mapped_column(Text)
    all_in_service_limit_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    outage_limit_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    capacity_reduction_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    capacity_reduction_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    remaining_capability_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    identity_match_status: Mapped[str] = mapped_column(String(40), nullable=False, default="MATCHED")
    quality_flag: Mapped[str | None] = mapped_column(String(80))
    vintage_sequence: Mapped[int | None] = mapped_column(Integer)
    is_first_vintage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_latest_vintage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prior_published_outage_limit_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    first_published_outage_limit_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    latest_published_outage_limit_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    limit_revision_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    publication_lead_days: Mapped[float | None] = mapped_column(Float)
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoIntertieScheduleHourly(Base):
    __tablename__ = "std_ieso_intertie_schedule_hourly"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "intertie_zone_name",
            "market_date",
            "hour_ending",
            name="uq_std_ieso_intertie_schedule_hourly_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    intertie_zone_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    scheduled_import_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    scheduled_export_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    net_schedule_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    recomputed_net_schedule_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoIntertieFlow5min(Base):
    __tablename__ = "std_ieso_intertie_flow_5min"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "intertie_zone_name",
            "market_date",
            "hour_ending",
            "interval_number",
            name="uq_std_ieso_intertie_flow_5min_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    market_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_number: Mapped[int] = mapped_column(Integer, nullable=False)
    intertie_zone_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    actual_flow_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoIntertieLimit(Base):
    __tablename__ = "std_ieso_intertie_limit"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "intertie_zone_name",
            "delivery_date",
            "hour_ending",
            "interval_number",
            name="uq_std_ieso_intertie_limit_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    source_family: Mapped[str] = mapped_column(String(40), nullable=False)
    grain: Mapped[str] = mapped_column(String(20), nullable=False)
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int | None] = mapped_column(Integer)
    interval_number: Mapped[int | None] = mapped_column(Integer)
    intertie_zone_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    price_type: Mapped[str | None] = mapped_column(String(80))
    limit_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    flag: Mapped[str | None] = mapped_column(String(40))
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoTraAuctionResult(Base):
    __tablename__ = "std_ieso_tra_auction_result"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "injection_zone",
            "withdrawal_zone",
            name="uq_std_ieso_tra_auction_result_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    auction_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    auction_type: Mapped[str] = mapped_column(String(8), nullable=False)
    auction_round: Mapped[str] = mapped_column(String(16), nullable=False)
    auction_round_close_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validity_period: Mapped[str | None] = mapped_column(String(80))
    validity_start: Mapped[date | None] = mapped_column(Date)
    validity_end: Mapped[date | None] = mapped_column(Date)
    injection_zone: Mapped[str] = mapped_column(String(160), nullable=False)
    withdrawal_zone: Mapped[str] = mapped_column(String(160), nullable=False)
    path_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    rights_awarded_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    auction_mcp: Mapped[float | None] = mapped_column(Numeric(16, 4))
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoTraTtc(Base):
    __tablename__ = "std_ieso_tra_ttc"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "path_name",
            name="uq_std_ieso_tra_ttc_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    auction_type: Mapped[str] = mapped_column(String(8), nullable=False)
    validity_start: Mapped[date | None] = mapped_column(Date, index=True)
    validity_end: Mapped[date | None] = mapped_column(Date)
    publish_date: Mapped[date | None] = mapped_column(Date)
    path_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    forecast_ttc_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    total_tr_available_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    total_tr_sold_mw: Mapped[float | None] = mapped_column(Numeric(14, 3))
    notes: Mapped[str | None] = mapped_column(Text)
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoDaIntertieLmp(Base):
    __tablename__ = "std_ieso_da_intertie_lmp"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "intertie_pl_name",
            "lmp_component",
            "delivery_date",
            "delivery_hour",
            name="uq_std_ieso_da_intertie_lmp_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    delivery_hour: Mapped[int] = mapped_column(Integer, nullable=False)
    intertie_pl_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    lmp_component: Mapped[str | None] = mapped_column(String(120))
    lmp: Mapped[float | None] = mapped_column(Numeric(16, 4))
    flag: Mapped[str | None] = mapped_column(String(40))
    publication_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandardizedIesoTtdcHourly(Base):
    __tablename__ = "std_ieso_ttdc_hourly"
    __table_args__ = (
        UniqueConstraint(
            "source_report_version_id",
            "trading_date",
            "hour_ending",
            "row_kind",
            name="uq_std_ieso_ttdc_hourly_grain",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_datasets.id"), nullable=False)
    source_ingestion_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("src_ingestions.id"), nullable=False)
    source_report_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("src_report_versions.id"), nullable=False, index=True
    )
    raw_artifact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("src_raw_artifacts.id"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    row_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    trading_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_kw: Mapped[float | None] = mapped_column(Numeric(18, 3))
    system_demand_mw: Mapped[float | None] = mapped_column(Numeric(16, 6))
    report_type: Mapped[str | None] = mapped_column(String(40))
    publication_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CuratedTransmissionTariffPeakHourly(Base):
    """Product 30 hourly grain with preliminary/final alignment."""

    __tablename__ = "cur_transmission_tariff_peak_hourly"
    __table_args__ = (
        UniqueConstraint("trading_date", "hour_ending", name="uq_cur_ttdc_hourly_grain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trading_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour_ending: Mapped[int] = mapped_column(Integer, nullable=False)
    year_month: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    preliminary_system_demand_mw: Mapped[float | None] = mapped_column(Numeric(16, 6))
    final_system_demand_mw: Mapped[float | None] = mapped_column(Numeric(16, 6))
    preliminary_to_final_adjustment_mw: Mapped[float | None] = mapped_column(Numeric(16, 6))
    adjustment_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    final_monthly_peak_mw: Mapped[float | None] = mapped_column(Numeric(16, 6))
    peak_hour_rank: Mapped[int | None] = mapped_column(Integer)
    distance_from_monthly_peak_mw: Mapped[float | None] = mapped_column(Numeric(16, 6))
    distance_from_monthly_peak_pct: Mapped[float | None] = mapped_column(Numeric(12, 4))
    is_final_monthly_peak: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    quality_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TrackB1BackfillProgress(Base):
    __tablename__ = "ops_track_b1_backfill_progress"
    __table_args__ = (UniqueConstraint("adapter_key", name="uq_ops_track_b1_backfill_adapter"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    adapter_key: Mapped[str] = mapped_column(String(80), nullable=False)
    files_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_downloaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_known: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_parsed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_parsed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_standardized: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_published: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    earliest_period: Mapped[str | None] = mapped_column(String(40))
    latest_period: Mapped[str | None] = mapped_column(String(40))
    remaining_periods: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    extra: Mapped[str | None] = mapped_column(Text)
