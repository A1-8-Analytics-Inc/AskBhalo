"""Snapshot HE15 actuals, rematerialize C01 hourly actuals, seed 1.1.0 contract."""
from datetime import date

from sqlalchemy import func, select, text

from data_platform.canonical.demand_actual import materialize_demand_actual_hourly
from data_platform.commercial.track_a import certify_track_a_products
from data_platform.db import session_scope
from data_platform.metadata.increment033_seed import seed_increment_033
from data_platform.metadata.increment032_seed import seed_increment_032
from data_platform.models.canonical import ConsumerProduct, MetricFormula
from data_platform.models.catalog import Metric
from data_platform.models.forecast import CuratedDemandActualHourly, CuratedRealtimeInterval
from data_platform.models.lineage import Transformation
from data_platform.models.track_a import CuratedDemandForecastHourlyVintage

TARGET = date(2026, 8, 25)
HOUR = 15


def _snapshot(session, label: str) -> dict:
    actual = session.scalar(
        select(CuratedDemandActualHourly).where(
            CuratedDemandActualHourly.market_date == TARGET,
            CuratedDemandActualHourly.hour_ending == HOUR,
        )
    )
    history = session.scalar(
        select(func.count()).select_from(CuratedRealtimeInterval).where(
            CuratedRealtimeInterval.market_date == TARGET,
            CuratedRealtimeInterval.hour_ending == HOUR,
        )
    )
    vintages = session.scalars(
        select(CuratedDemandForecastHourlyVintage).where(
            CuratedDemandForecastHourlyVintage.delivery_date == TARGET,
            CuratedDemandForecastHourlyVintage.hour_ending == HOUR,
            CuratedDemandForecastHourlyVintage.is_last_pre_delivery.is_(True),
        )
    ).all()
    last_pre = None
    if vintages and actual and actual.actual_average_demand_mw is not None:
        row = vintages[0]
        last_pre = {
            "forecast_average_demand_mw": float(row.forecast_average_demand_mw) if row.forecast_average_demand_mw is not None else None,
            "forecast_peak_demand_mw": float(row.forecast_peak_demand_mw) if row.forecast_peak_demand_mw is not None else None,
            "forecast_ontario_demand_mw": float(row.forecast_ontario_demand_mw) if row.forecast_ontario_demand_mw is not None else None,
        }
        if last_pre["forecast_average_demand_mw"] is not None:
            last_pre["product1_error_mw"] = float(actual.actual_average_demand_mw) - last_pre["forecast_average_demand_mw"]
        if last_pre["forecast_peak_demand_mw"] is not None and actual.actual_peak_demand_mw is not None:
            last_pre["product2_error_mw"] = float(actual.actual_peak_demand_mw) - last_pre["forecast_peak_demand_mw"]
        if last_pre["forecast_ontario_demand_mw"] is not None:
            last_pre["product4_deviation_mw"] = float(actual.actual_average_demand_mw) - last_pre["forecast_ontario_demand_mw"]
    payload = {
        "label": label,
        "actual_average_demand_mw": float(actual.actual_average_demand_mw) if actual else None,
        "actual_peak_demand_mw": float(actual.actual_peak_demand_mw) if actual else None,
        "ontario_demand_mwh": float(actual.ontario_demand_mwh) if actual and actual.ontario_demand_mwh is not None else None,
        "actual_interval_count": actual.actual_interval_count if actual else None,
        "actual_completeness_status": actual.actual_completeness_status if actual else None,
        "publishable": actual.publishable if actual else None,
        "publication_history_rows": history,
        "last_pre": last_pre,
        "last_pre_vintage_count": len(vintages),
    }
    print(label, payload)
    return payload


with session_scope() as session:
    db = session.execute(text("select current_database()")).scalar()
    assert db == "askbhalo", db
    before = _snapshot(session, "BEFORE")
    seed_increment_032(session)
    seed_increment_033(session)
    hours = materialize_demand_actual_hourly(session)
    after = _snapshot(session, "AFTER")
    cert = certify_track_a_products(session)
    avg = session.scalar(select(Metric).where(Metric.slug == "actual_average_demand_mw"))
    peak = session.scalar(select(Metric).where(Metric.slug == "actual_peak_demand_mw"))
    transform = session.get(Transformation, "rt_ontario_demand_unique_interval")
    formulas = session.execute(
        select(MetricFormula.metric_slug, MetricFormula.formula_version).where(
            MetricFormula.metric_slug.in_(["actual_average_demand_mw", "actual_peak_demand_mw"])
        )
    ).all()
    products = session.scalars(select(ConsumerProduct).where(ConsumerProduct.product_code.between(1, 6))).all()
    completeness = session.execute(
        text(
            """
            select actual_completeness_status, actual_interval_count, count(*)
            from cur_demand_actual_hourly
            group by 1, 2
            order by 1, 2
            """
        )
    ).fetchall()
    print("database", db)
    print("hours_materialized", hours)
    print("metric_versions", avg.formula_version if avg else None, peak.formula_version if peak else None)
    print("formulas", formulas)
    print("transform", None if transform is None else (transform.id, transform.version, transform.active))
    print("cert", cert)
    print("product_lifecycle", [(row.product_code, row.lifecycle, row.data_available, row.api_available, row.download_available) for row in products])
    print("completeness_histogram", completeness)
    print("BEFORE", before)
    print("AFTER", after)
