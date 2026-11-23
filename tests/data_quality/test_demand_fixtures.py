from datetime import date, datetime, timezone

from data_platform.ingestion.sources.ieso.demand import IESODemandAdapter
from data_platform.quality import QualityContext, QualityEngine
from data_platform.quality.publication import HOURLY_DEMAND_CSV_EXPECTATION
from data_platform.quality.rules import demand_quality_rules
from tests.conftest import read_fixture

ADAPTER = IESODemandAdapter()


def _ctx(frame, mode="historical", now=None):
    return QualityContext(
        frame=frame,
        target_dataset="std_ieso_demand_hourly",
        mode=mode,
        freshness_target_hours=36,
        now=now or datetime(2026, 8, 25, tzinfo=timezone.utc),
        source_dataset_id="ds",
        source_ingestion_id="ing",
        geography_id="geo",
        metric_slugs=["ontario_electricity_demand", "market_demand"],
        publication_expectation=HOURLY_DEMAND_CSV_EXPECTATION,
    )


def _run(name: str, mode="historical"):
    parsed = ADAPTER.parse(read_fixture(name))
    standardized = ADAPTER.standardize(parsed)
    results = QualityEngine(demand_quality_rules()).run(_ctx(standardized, mode=mode))
    return {item.rule_id: item for item in results}


def test_valid_fixture_passes_critical_rules():
    results = _run("ieso_demand_valid.csv")
    critical = [item for item in results.values() if item.severity == "critical"]
    assert all(item.result == "passed" for item in critical)


def test_duplicates_fail_uniqueness():
    results = _run("ieso_demand_duplicates.csv")
    assert results["DQ-DEMAND-004"].result == "failed"


def test_missing_values_fail_completeness():
    results = _run("ieso_demand_missing.csv")
    assert results["DQ-DEMAND-003"].result == "failed"


def test_malformed_hours_fail_hour_range():
    results = _run("ieso_demand_malformed_hours.csv")
    assert results["DQ-DEMAND-005"].result == "failed"


def test_negative_demand_fails_plausibility():
    results = _run("ieso_demand_negative.csv")
    assert results["DQ-DEMAND-006"].result == "failed"


def test_wrong_schema_is_rejected_before_quality():
    validation = ADAPTER.validate_source(read_fixture("ieso_demand_wrong_schema.csv"))
    assert validation.ok is False


def test_critical_failure_blocks_publication_signal():
    results = list(_run("ieso_demand_negative.csv").values())
    assert QualityEngine.has_critical_failure(results)
    assert QualityEngine.overall_status(results) == "failed"


def test_historical_missing_hour_warns_not_current_partial():
    header = "Hourly Demand Report,,,\nCreated at 2026-01-31 07:30:13,,,\nFor 2025,,,\nDate,Hour,Market Demand,Ontario Demand\n"
    rows = []
    for hour in range(1, 25):
        rows.append(f"2025-01-01,{hour},17000,14000")
    for hour in range(2, 25):
        rows.append(f"2025-01-02,{hour},17000,14000")
    payload = (header + "\n".join(rows) + "\n").encode()
    parsed = ADAPTER.parse(payload)
    standardized = ADAPTER.standardize(parsed)
    results = {item.rule_id: item for item in QualityEngine(demand_quality_rules()).run(_ctx(standardized))}
    assert results["DQ-DEMAND-007"].result == "warning"
    details = results["DQ-DEMAND-007"].details
    assert details["completeness_state"] == "MISSING"
    assert details["missing_periods"][0]["hour_ending"] == 2 or any(
        p["market_date"] == "2025-01-02" and p["hour_ending"] == 1 for p in details["missing_periods"]
    )


def test_current_partial_day_passes_continuity():
    from data_platform.ingestion.sources.ieso.time_model import EST

    now = datetime(2026, 8, 25, 18, 0, tzinfo=EST)
    header = "Hourly Demand Report,,,\nCreated at 2026-08-25 07:30:13,,,\nFor 2026,,,\nDate,Hour,Market Demand,Ontario Demand\n"
    rows = [f"2026-08-24,{hour},17000,14000" for hour in range(1, 25)]
    rows += [f"2026-08-25,{hour},17000,14000" for hour in range(1, 9)]
    payload = (header + "\n".join(rows) + "\n").encode()
    parsed = ADAPTER.parse(payload)
    standardized = ADAPTER.standardize(parsed)
    results = {
        item.rule_id: item
        for item in QualityEngine(demand_quality_rules()).run(_ctx(standardized, mode="current", now=now))
    }
    assert results["DQ-DEMAND-007"].result == "passed"
    assert results["DQ-DEMAND-007"].details["completeness_state"] == "EXPECTED_PARTIAL"
