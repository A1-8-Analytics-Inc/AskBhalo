from datetime import date, datetime, timedelta, timezone

from data_platform.ingestion.sources.ieso.time_model import EST
from data_platform.quality.completeness import (
    classify_timeliness,
    evaluate_hourly_completeness,
    latest_closed_hour,
)
from data_platform.quality.publication import HOURLY_DEMAND_CSV_EXPECTATION


def _keys(*pairs):
    return [(date.fromisoformat(d) if isinstance(d, str) else d, h) for d, h in pairs]


def test_historical_complete_period_passes():
    keys = [(date(2025, 1, 1), h) for h in range(1, 25)] + [(date(2025, 1, 2), h) for h in range(1, 25)]
    report = evaluate_hourly_completeness(
        keys,
        now=datetime(2026, 8, 25, tzinfo=timezone.utc),
        mode="historical",
        expectation=HOURLY_DEMAND_CSV_EXPECTATION,
    )
    assert report.completeness_state == "COMPLETE"
    assert report.missing_count == 0


def test_historical_missing_hour_is_flagged():
    keys = [(date(2025, 5, 1), h) for h in range(2, 25)]
    keys = [(date(2025, 4, 30), h) for h in range(1, 25)] + keys + [(date(2025, 5, 2), h) for h in range(1, 25)]
    report = evaluate_hourly_completeness(
        keys,
        now=datetime(2026, 8, 25, tzinfo=timezone.utc),
        mode="historical",
        expectation=HOURLY_DEMAND_CSV_EXPECTATION,
    )
    assert report.completeness_state == "MISSING"
    assert report.quality_origin == "SOURCE"
    assert any(p.market_date == date(2025, 5, 1) and p.hour_ending == 1 for p in report.missing_periods)
    assert all(p.root_cause == "SOURCE_MISSING" for p in report.missing_periods)


def test_current_partial_day_is_expected_partial():
    now = datetime(2026, 8, 25, 18, 0, tzinfo=EST)
    keys = [(date(2026, 8, 24), h) for h in range(1, 25)] + [(date(2026, 8, 25), h) for h in range(1, 9)]
    report = evaluate_hourly_completeness(
        keys,
        now=now,
        mode="current",
        expectation=HOURLY_DEMAND_CSV_EXPECTATION,
    )
    assert report.completeness_state == "EXPECTED_PARTIAL"
    assert report.missing_count == 0
    assert report.expected_partial_count == 16
    assert all(p.completeness_state == "EXPECTED_PARTIAL" for p in report.expected_partial_periods)


def test_publisher_lag_distinct_from_processing_lag():
    now = datetime(2026, 8, 25, 18, 0, tzinfo=timezone.utc)
    stale = datetime(2026, 8, 22, 12, 0, tzinfo=timezone.utc)
    lag = classify_timeliness(
        now=now,
        frontier_date=date(2026, 8, 22),
        frontier_hour_ending=24,
        source_modified_at=stale,
        last_successful_ingestion_at=stale,
        expectation=HOURLY_DEMAND_CSV_EXPECTATION,
        mode="current",
    )
    assert lag == "SOURCE_LAG"

    late = classify_timeliness(
        now=now,
        frontier_date=date(2026, 8, 22),
        frontier_hour_ending=24,
        source_modified_at=datetime(2026, 8, 25, 12, 0, tzinfo=timezone.utc),
        last_successful_ingestion_at=stale,
        expectation=HOURLY_DEMAND_CSV_EXPECTATION,
        mode="current",
    )
    assert late == "PROCESSING_LAG"


def test_latest_closed_hour_est():
    assert latest_closed_hour(datetime(2026, 8, 25, 13, 30, tzinfo=EST)) == (date(2026, 8, 25), 13)
    assert latest_closed_hour(datetime(2026, 8, 25, 0, 30, tzinfo=EST)) == (date(2026, 8, 24), 24)


def test_does_not_use_today_times_24():
    now = datetime(2026, 8, 25, 20, 0, tzinfo=EST)
    keys = [(date(2026, 8, 25), h) for h in range(1, 11)]
    report = evaluate_hourly_completeness(
        keys,
        now=now,
        mode="current",
        expectation=HOURLY_DEMAND_CSV_EXPECTATION,
    )
    assert report.completeness_state == "EXPECTED_PARTIAL"
    closed_missing = [p for p in report.missing_periods]
    assert closed_missing == []
