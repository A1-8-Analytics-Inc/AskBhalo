"""Derived demand analytics.

Hourly source values are average (or integrated) demand in megawatts over a
one-hour EST interval. Energy-equivalent megawatt-hours are therefore:

    energy_mwh = demand_mw × 1 hour

No other duration conversion is applied. Peak/min/average remain in MW.
"""

from __future__ import annotations

from datetime import datetime

import polars as pl
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from data_platform.models.curated import (
    CuratedElectricityDemandAnnual,
    CuratedElectricityDemandDaily,
    CuratedElectricityDemandHourly,
    CuratedElectricityDemandMonthly,
)


def rebuild_derived(
    session: Session,
    *,
    geography_id,
    product_version: str,
    now: datetime,
) -> None:
    rows = session.scalars(
        select(CuratedElectricityDemandHourly).where(
            CuratedElectricityDemandHourly.geography_id == geography_id
        )
    ).all()
    if not rows:
        return

    frame = pl.DataFrame(
        {
            "market_date": [r.market_date for r in rows],
            "hour_ending": [r.hour_ending for r in rows],
            "ontario_demand_mw": [float(r.ontario_demand_mw) for r in rows],
            "market_demand_mw": [float(r.market_demand_mw) for r in rows],
        }
    )
    _rebuild_daily(session, frame, geography_id, product_version, now)
    _rebuild_monthly(session, frame, geography_id, product_version, now)
    _rebuild_annual(session, frame, geography_id, product_version, now)


def _rebuild_daily(session, frame: pl.DataFrame, geography_id, product_version, now) -> None:
    peak_hour = (
        frame.sort(["market_date", "ontario_demand_mw", "hour_ending"], descending=[False, True, False])
        .group_by("market_date")
        .agg(pl.col("hour_ending").first().alias("ontario_peak_hour_ending"))
    )
    daily = (
        frame.group_by("market_date")
        .agg(
            pl.len().alias("hour_count"),
            pl.col("ontario_demand_mw").mean().alias("ontario_demand_avg_mw"),
            pl.col("ontario_demand_mw").max().alias("ontario_demand_peak_mw"),
            pl.col("ontario_demand_mw").min().alias("ontario_demand_min_mw"),
            pl.col("ontario_demand_mw").sum().alias("ontario_energy_mwh"),
            pl.col("market_demand_mw").mean().alias("market_demand_avg_mw"),
            pl.col("market_demand_mw").max().alias("market_demand_peak_mw"),
            pl.col("market_demand_mw").min().alias("market_demand_min_mw"),
            pl.col("market_demand_mw").sum().alias("market_energy_mwh"),
        )
        .join(peak_hour, on="market_date")
        .sort("market_date")
    )
    session.execute(
        delete(CuratedElectricityDemandDaily).where(
            CuratedElectricityDemandDaily.geography_id == geography_id
        )
    )
    for row in daily.iter_rows(named=True):
        session.add(
            CuratedElectricityDemandDaily(
                geography_id=geography_id,
                market_date=row["market_date"],
                hour_count=int(row["hour_count"]),
                ontario_demand_avg_mw=row["ontario_demand_avg_mw"],
                ontario_demand_peak_mw=row["ontario_demand_peak_mw"],
                ontario_demand_min_mw=row["ontario_demand_min_mw"],
                ontario_energy_mwh=row["ontario_energy_mwh"],
                ontario_peak_hour_ending=int(row["ontario_peak_hour_ending"]),
                market_demand_avg_mw=row["market_demand_avg_mw"],
                market_demand_peak_mw=row["market_demand_peak_mw"],
                market_demand_min_mw=row["market_demand_min_mw"],
                market_energy_mwh=row["market_energy_mwh"],
                data_product_version=product_version,
                created_at=now,
            )
        )


def _rebuild_monthly(session, frame: pl.DataFrame, geography_id, product_version, now) -> None:
    monthly = (
        frame.with_columns(
            pl.col("market_date").dt.year().alias("year"),
            pl.col("market_date").dt.month().alias("month"),
        )
        .group_by(["year", "month"])
        .agg(
            pl.len().alias("hour_count"),
            pl.col("ontario_demand_mw").mean().alias("ontario_demand_avg_mw"),
            pl.col("ontario_demand_mw").max().alias("ontario_demand_peak_mw"),
            pl.col("ontario_demand_mw").min().alias("ontario_demand_min_mw"),
            pl.col("ontario_demand_mw").sum().alias("ontario_energy_mwh"),
            pl.col("market_demand_mw").mean().alias("market_demand_avg_mw"),
            pl.col("market_demand_mw").max().alias("market_demand_peak_mw"),
            pl.col("market_demand_mw").min().alias("market_demand_min_mw"),
            pl.col("market_demand_mw").sum().alias("market_energy_mwh"),
        )
        .sort(["year", "month"])
    )
    lookup = {
        (row["year"], row["month"]): row
        for row in monthly.iter_rows(named=True)
    }
    session.execute(
        delete(CuratedElectricityDemandMonthly).where(
            CuratedElectricityDemandMonthly.geography_id == geography_id
        )
    )
    for row in monthly.iter_rows(named=True):
        prior = lookup.get((row["year"] - 1, row["month"]))
        peak_yoy = (
            row["ontario_demand_peak_mw"] - prior["ontario_demand_peak_mw"] if prior else None
        )
        avg_yoy = (
            row["ontario_demand_avg_mw"] - prior["ontario_demand_avg_mw"] if prior else None
        )
        session.add(
            CuratedElectricityDemandMonthly(
                geography_id=geography_id,
                year=int(row["year"]),
                month=int(row["month"]),
                hour_count=int(row["hour_count"]),
                ontario_demand_avg_mw=row["ontario_demand_avg_mw"],
                ontario_demand_peak_mw=row["ontario_demand_peak_mw"],
                ontario_demand_min_mw=row["ontario_demand_min_mw"],
                ontario_energy_mwh=row["ontario_energy_mwh"],
                market_demand_avg_mw=row["market_demand_avg_mw"],
                market_demand_peak_mw=row["market_demand_peak_mw"],
                market_demand_min_mw=row["market_demand_min_mw"],
                market_energy_mwh=row["market_energy_mwh"],
                ontario_peak_yoy_change_mw=peak_yoy,
                ontario_avg_yoy_change_mw=avg_yoy,
                data_product_version=product_version,
                created_at=now,
            )
        )


def _rebuild_annual(session, frame: pl.DataFrame, geography_id, product_version, now) -> None:
    annual = (
        frame.with_columns(pl.col("market_date").dt.year().alias("year"))
        .group_by("year")
        .agg(
            pl.len().alias("hour_count"),
            pl.col("ontario_demand_mw").mean().alias("ontario_demand_avg_mw"),
            pl.col("ontario_demand_mw").max().alias("ontario_demand_peak_mw"),
            pl.col("ontario_demand_mw").min().alias("ontario_demand_min_mw"),
            pl.col("ontario_demand_mw").sum().alias("ontario_energy_mwh"),
        )
        .sort("year")
    )
    lookup = {row["year"]: row for row in annual.iter_rows(named=True)}
    session.execute(
        delete(CuratedElectricityDemandAnnual).where(
            CuratedElectricityDemandAnnual.geography_id == geography_id
        )
    )
    for row in annual.iter_rows(named=True):
        prior = lookup.get(row["year"] - 1)
        peak_yoy = row["ontario_demand_peak_mw"] - prior["ontario_demand_peak_mw"] if prior else None
        avg_yoy = row["ontario_demand_avg_mw"] - prior["ontario_demand_avg_mw"] if prior else None
        avg_pct = (avg_yoy / prior["ontario_demand_avg_mw"]) if prior and prior["ontario_demand_avg_mw"] else None
        session.add(
            CuratedElectricityDemandAnnual(
                geography_id=geography_id,
                year=int(row["year"]),
                hour_count=int(row["hour_count"]),
                ontario_demand_avg_mw=row["ontario_demand_avg_mw"],
                ontario_demand_peak_mw=row["ontario_demand_peak_mw"],
                ontario_demand_min_mw=row["ontario_demand_min_mw"],
                ontario_energy_mwh=row["ontario_energy_mwh"],
                ontario_peak_yoy_change_mw=peak_yoy,
                ontario_avg_yoy_change_mw=avg_yoy,
                ontario_avg_yoy_change_pct=avg_pct,
                data_product_version=product_version,
                created_at=now,
            )
        )
