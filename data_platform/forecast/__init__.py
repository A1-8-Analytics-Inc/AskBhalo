"""Governed comparability and forecast-error publication gates."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.governance.prohibited import blocks_ontario_demand_forecast_error
from data_platform.models.catalog import Metric
from data_platform.models.forecast import MetricComparability

ERROR_ELIGIBLE = {"EXACTLY_COMPARABLE"}
ERROR_ELIGIBLE_WITH_TRANSFORM = {"COMPARABLE_WITH_TRANSFORMATION"}


def error_is_publishable(row: MetricComparability, forecast_slug: str | None = None, actual_slug: str | None = None) -> bool:
    if forecast_slug and actual_slug and blocks_ontario_demand_forecast_error(forecast_slug, actual_slug):
        return False
    if row.comparability_status in ERROR_ELIGIBLE:
        return True
    if row.comparability_status in ERROR_ELIGIBLE_WITH_TRANSFORM and row.transformation_approved:
        return True
    return False


def get_comparability(session: Session, forecast_metric_id, actual_metric_id) -> MetricComparability | None:
    return session.scalar(
        select(MetricComparability).where(
            MetricComparability.forecast_metric_id == forecast_metric_id,
            MetricComparability.actual_metric_id == actual_metric_id,
        )
    )


def comparability_for_slugs(session: Session, forecast_slug: str, actual_slug: str) -> MetricComparability | None:
    forecast = session.scalar(select(Metric).where(Metric.slug == forecast_slug))
    actual = session.scalar(select(Metric).where(Metric.slug == actual_slug))
    if forecast is None or actual is None:
        return None
    return get_comparability(session, forecast.id, actual.id)


def signed_error_mw(forecast_value: float, actual_value: float) -> float:
    """forecast − actual. Positive = over-forecast. Negative = under-forecast."""
    return float(forecast_value) - float(actual_value)


def absolute_error_mw(forecast_value: float, actual_value: float) -> float:
    return abs(signed_error_mw(forecast_value, actual_value))


def signed_percentage_error(forecast_value: float, actual_value: float) -> float | None:
    if actual_value == 0:
        return None
    return signed_error_mw(forecast_value, actual_value) / float(actual_value)
