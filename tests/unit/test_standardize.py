from data_platform.ingestion.sources.ieso.demand import IESODemandAdapter
from tests.conftest import read_fixture


def test_standardize_preserves_source_values_and_derives_intervals():
    adapter = IESODemandAdapter()
    parsed = adapter.parse(read_fixture("ieso_demand_valid.csv"))
    standardized = adapter.standardize(parsed)
    first = standardized.row(0, named=True)
    assert first["ontario_demand_mw"] == 13887
    assert first["market_demand_mw"] == 17247
    assert first["hour_ending"] == 1
    assert first["source_record_reference"] == "2025-01-01 HE01"
    assert first["timezone"] == "EST"
    assert first["interval_end_utc"] > first["interval_start_utc"]
