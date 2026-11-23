from datetime import date, datetime, timedelta, timezone

from data_platform.hashing import observation_id, schema_fingerprint, sha256_hex
from data_platform.ingestion.sources.ieso.parser import parse_ieso_demand_csv, validate_ieso_demand_csv
from data_platform.ingestion.sources.ieso.time_model import EST, hour_ending_to_intervals
from tests.conftest import read_fixture


def test_sha256_is_stable():
    assert sha256_hex(b"ask-bhalo") == sha256_hex(b"ask-bhalo")
    assert sha256_hex(b"a") != sha256_hex(b"b")
    assert len(sha256_hex(b"x")) == 64


def test_schema_fingerprint_normalizes_whitespace():
    assert schema_fingerprint("Date,Hour,Market Demand,Ontario Demand") == schema_fingerprint(
        "Date, Hour, Market Demand, Ontario Demand"
    )


def test_observation_id_is_deterministic():
    first = observation_id("bhalo:geo:ca:on", "2025-01-01", 1)
    second = observation_id("bhalo:geo:ca:on", "2025-01-01", 1)
    assert first == second
    assert observation_id("bhalo:geo:ca:on", "2025-01-01", 2) != first


def test_parser_reads_ieso_header_and_values():
    frame = parse_ieso_demand_csv(read_fixture("ieso_demand_valid.csv"))
    assert frame.height == 48
    assert frame["source_date"][0] == "2025-01-01"
    assert frame["source_hour"][0] == "1"
    assert frame["source_ontario_demand"][0] == "13887"
    assert frame["source_market_demand"][0] == "17247"


def test_validate_rejects_wrong_schema():
    result = validate_ieso_demand_csv(read_fixture("ieso_demand_wrong_schema.csv"))
    assert result.ok is False
    assert result.errors


def test_validate_warns_on_extra_columns():
    result = validate_ieso_demand_csv(read_fixture("ieso_demand_schema_drift.csv"))
    assert result.ok is True
    assert result.warnings


def test_hour_ending_one_is_midnight_est():
    intervals = hour_ending_to_intervals(date(2025, 1, 1), 1)
    assert intervals["interval_start_local"] == datetime(2025, 1, 1, 0, 0, tzinfo=EST)
    assert intervals["interval_end_local"] == datetime(2025, 1, 1, 1, 0, tzinfo=EST)
    assert intervals["interval_start_utc"] == datetime(2025, 1, 1, 5, 0, tzinfo=timezone.utc)


def test_hour_ending_24_ends_next_day():
    intervals = hour_ending_to_intervals(date(2025, 1, 1), 24)
    assert intervals["interval_start_local"] == datetime(2025, 1, 1, 23, 0, tzinfo=EST)
    assert intervals["interval_end_local"] == datetime(2025, 1, 2, 0, 0, tzinfo=EST)


def test_dst_spring_forward_still_has_est_hour_3():
    """2025-03-09 America/Toronto skips 02:00. IESO still publishes HE 3 in EST."""
    intervals = hour_ending_to_intervals(date(2025, 3, 9), 3)
    assert intervals["interval_start_local"] == datetime(2025, 3, 9, 2, 0, tzinfo=EST)
    assert intervals["interval_end_utc"] - intervals["interval_start_utc"] == timedelta(hours=1)
    # Consecutive EST hours remain consecutive in UTC.
    he2 = hour_ending_to_intervals(date(2025, 3, 9), 2)
    he4 = hour_ending_to_intervals(date(2025, 3, 9), 4)
    assert he2["interval_end_utc"] == intervals["interval_start_utc"]
    assert intervals["interval_end_utc"] == he4["interval_start_utc"]


def test_dst_fall_back_does_not_duplicate_est_hour():
    """2025-11-02 America/Toronto repeats 01:00. IESO still publishes a single HE 2."""
    he1 = hour_ending_to_intervals(date(2025, 11, 2), 1)
    he2 = hour_ending_to_intervals(date(2025, 11, 2), 2)
    he3 = hour_ending_to_intervals(date(2025, 11, 2), 3)
    assert he1["interval_end_utc"] == he2["interval_start_utc"]
    assert he2["interval_end_utc"] == he3["interval_start_utc"]
    assert he2["interval_end_utc"] - he2["interval_start_utc"] == timedelta(hours=1)
