import io
import zipfile
from datetime import date, datetime

from data_platform.canonical.demand_actual import aggregate_intervals, forecast_improvement_mw
from data_platform.governance.prohibited import blocks_ontario_demand_forecast_error
from data_platform.ingestion.sources.ieso.adequacy_parser import (
    ape_pct,
    demand_forecast_error_mw,
    parse_adequacy_xml,
    peak_applicability,
)
from data_platform.ingestion.sources.ieso.fsa_parser import (
    geographic_precision,
    iter_fsa_rows,
    kwh_to_mwh,
    peak_to_average_ratio,
    profile_fsa_zip,
    share_pct,
    source_value_status,
)
from data_platform.ingestion.sources.ieso.ieso_report_listing import parse_ieso_report_filename
from data_platform.ingestion.sources.ieso.industrial_parser import (
    SECTOR_CAVEAT,
    mom_growth_pct,
    parse_industrial_xml,
    sector_share_pct,
)
from data_platform.metadata.increment032.governance import PROHIBITED
from tests.conftest import read_fixture


def _fsa_zip() -> bytes:
    csv = (
        "\\Created at 2026-05-17 12:00:00\n"
        "\\For 2026-04\n"
        "FSA, DATE, HOUR, CUSTOMER_TYPE, PRICE_PLAN, TOTAL_CONSUMPTION, PREMISE_COUNT\n"
        "M5V,2026-04-01,1,Residential,TOU,1234.5,10\n"
        "L6,2026-04-01,1,Residential,TOU,50.0,3\n"
        "M5V,2026-04-01,1,SGS <50kW,Tiered,,5\n"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("PUB_HourlyConsumptionByFSA_202604/PUB_HourlyConsumptionByFSA_202604_v1.csv", csv)
        archive.writestr("PUB_HourlyConsumptionByFSA_202604/README.txt", "privacy aggregated geography may not be 3 characters")
    return buffer.getvalue()


def test_adequacy_vintages_parse_created_at_and_keep_publisher_forecast_ontario_demand():
    first = parse_adequacy_xml(read_fixture("ieso_adequacy.xml"))
    second = parse_adequacy_xml(read_fixture("ieso_adequacy_v2.xml"))
    assert first.delivery_date == second.delivery_date == date(2026, 8, 25)
    assert first.created_at != second.created_at
    assert first.hours[0]["forecast_ontario_demand_mw"] == 14800
    assert first.hours[0]["forecast_average_demand_mw"] == 14000
    assert first.hours[0]["forecast_peak_demand_mw"] == 18000
    assert first.hours[0]["forecast_ontario_demand_mw"] != first.hours[0]["forecast_average_demand_mw"]
    assert second.hours[0]["forecast_average_demand_mw"] == 15000
    assert first.hours[0]["forecast_energy_capacity_excess_shortfall_mwh"] == 1800


def test_peak_outside_horizon_is_expected_partial_not_zero():
    parsed = parse_adequacy_xml(read_fixture("ieso_adequacy_day11.xml"))
    row = parsed.hours[0]
    assert row["forecast_peak_demand_mw"] is None
    assert row["forecast_peak_applicability"] == "OUTSIDE_PUBLISHER_HORIZON"
    assert row["quality_status"] == "expected_partial"
    assert peak_applicability(
        created_at=datetime(2026, 8, 14, 8, 0),
        delivery_date=date(2026, 8, 25),
        raw_value="",
        peak_section_present=True,
    ) == "OUTSIDE_PUBLISHER_HORIZON"


def test_source_blank_is_not_zero():
    assert source_value_status(consumption="", premise="") == "SOURCE_BLANK"
    assert source_value_status(consumption="", premise="3") == "SUPPRESSED_OR_REMOVED"
    assert peak_applicability(
        created_at=datetime(2026, 8, 24, 8, 0),
        delivery_date=date(2026, 8, 25),
        raw_value="",
        peak_section_present=True,
    ) == "SOURCE_BLANK"


def test_actual_average_and_peak_require_valid_intervals():
    from data_platform.ingestion.sources.ieso.totals_parser import realtime_interval_bounds

    class Interval:
        def __init__(self, mw, number, status="validated", version="v1", latest=True):
            bounds = realtime_interval_bounds(date(2026, 8, 25), 1, number)
            self.is_latest_known_version = latest
            self.ontario_demand_mw = mw
            self.quality_status = status
            self.geography_id = "g"
            self.market_date = date(2026, 8, 25)
            self.hour_ending = 1
            self.interval_number = number
            self.interval_start_local = bounds["interval_start_local"]
            self.interval_end_local = bounds["interval_end_local"]
            self.source_dataset_id = "ds"
            self.source_report_version_id = version
            self.report_created_at = datetime(2026, 8, 25, 1, 0)
            self.retrieved_at = datetime(2026, 8, 25, 1, 0)
            self.created_at = datetime(2026, 8, 25, 1, 0)

    complete = [Interval(100 + i, i + 1) for i in range(12)]
    rows = aggregate_intervals(complete)
    assert rows[0]["actual_average_demand_mw"] == sum(range(100, 112)) / 12
    assert rows[0]["actual_peak_demand_mw"] == 111
    assert rows[0]["actual_interval_count"] == 12
    assert rows[0]["expected_interval_count"] == 12
    assert rows[0]["actual_completeness_status"] == "COMPLETE"
    assert rows[0]["publishable"] is True
    partial = complete[:11]
    incomplete = aggregate_intervals(partial)[0]
    assert incomplete["actual_interval_count"] == 11
    assert incomplete["actual_completeness_status"] == "INCOMPLETE"
    assert incomplete["publishable"] is False
    assert incomplete["actual_peak_demand_mw"] == 110


def test_average_and_peak_error_sign_is_actual_minus_forecast():
    assert demand_forecast_error_mw(15100, 14000) == 1100
    assert demand_forecast_error_mw(14000, 15100) == -1100
    assert ape_pct(0, 100) is None
    assert ape_pct(15100, 1100) == abs(1100) / 15100 * 100


def test_forecast_improvement_positive_means_later_forecast_improved():
    assert forecast_improvement_mw(14000, 15000, 15100) > 0
    assert forecast_improvement_mw(15000, 14000, 15100) < 0


def test_total_load_forecast_error_remains_prohibited():
    assert blocks_ontario_demand_forecast_error("ieso_day_ahead_total_load", "ontario_electricity_demand")
    keys = {row["key"] for row in PROHIBITED}
    assert "da_total_load_rt_total_load_as_ontario_demand_forecast_error" in keys
    assert "pd_total_load_rt_total_load_as_ontario_demand_forecast_error" in keys
    assert "sum_industrial_sectors_as_total_directly_connected_load" in keys


def test_fsa_zip_schema_privacy_and_unit_conversion():
    payload = _fsa_zip()
    profile = profile_fsa_zip(payload)
    assert profile.csv_member
    rows = list(iter_fsa_rows(payload))
    assert len(rows) == 3
    three = next(row for row in rows if row["geographic_area_code"] == "M5V" and row["customer_type"] == "Residential")
    privacy = next(row for row in rows if row["geographic_area_code"] == "L6")
    blank = next(row for row in rows if row["source_value_status"] != "OBSERVED")
    assert geographic_precision("M5V") == "FSA"
    assert geographic_precision("L6") == "PRIVACY_AGGREGATED"
    assert privacy["geographic_precision"] == "PRIVACY_AGGREGATED"
    assert three["total_consumption_kwh"] == 1234.5
    assert three["premise_count"] == 10
    assert three["customer_type"] == "Residential"
    assert three["price_plan"] == "TOU"
    assert kwh_to_mwh(1234.5) == 1.2345
    assert blank["total_consumption_kwh"] is None
    assert blank["source_value_status"] == "SUPPRESSED_OR_REMOVED"
    assert share_pct(50, 0) is None
    assert share_pct(50, 100) == 50
    assert peak_to_average_ratio([10, 20, 30]) == 30 / 20
    assert peak_to_average_ratio([0, 0]) is None
    assert three["published_at"] is not None
    assert three["published_at"].tzinfo is not None


def test_fsa_backfill_excludes_current_pointer(tmp_path):
    from unittest.mock import MagicMock

    from data_platform.config import Settings
    from data_platform.orchestration.track_a_capture import TRACK_A_TARGETS, TrackACapturePipeline

    html = """
    <a href="PUB_HourlyConsumptionByFSA.zip">current</a>
    <a href="PUB_HourlyConsumptionByFSA_202604_v1.zip">apr</a>
    <a href="PUB_HourlyConsumptionByFSA_202603_v1.zip">mar</a>
    """
    pipeline = TrackACapturePipeline(MagicMock(), settings=Settings(raw_storage_path=str(tmp_path)))
    items = pipeline._discover(
        TRACK_A_TARGETS["ieso-fsa"],
        current=False,
        local_path=None,
        listing_html=html,
        recent_months=13,
    )
    assert [item.filename for item in items] == [
        "PUB_HourlyConsumptionByFSA_202604_v1.zip",
        "PUB_HourlyConsumptionByFSA_202603_v1.zip",
    ]
    assert all(not item.is_current_pointer for item in items)


def test_industrial_preserves_directly_connected_and_blocks_unsafe_share():
    parsed = parse_industrial_xml(read_fixture("ieso_industrial.xml"))
    assert parsed.report_month == "202601"
    roles = {row["aggregation_role"] for row in parsed.hours}
    assert "LEAF_SECTOR" in roles
    assert "DIRECTLY_CONNECTED_TOTAL" in roles
    dcl = [row for row in parsed.hours if row["aggregation_role"] == "DIRECTLY_CONNECTED_TOTAL"]
    leaves = [row for row in parsed.hours if row["aggregation_role"] == "LEAF_SECTOR" and row["hour_ending"] == 1]
    assert dcl[0]["reported_load_mwh"] == 5000
    assert dcl[0]["reported_load_mwh"] != sum(row["reported_load_mwh"] for row in leaves)
    assert SECTOR_CAVEAT in dcl[0]["naics_context"]
    assert mom_growth_pct(120, 100) == 20
    assert mom_growth_pct(120, None) is None
    assert mom_growth_pct(120, 0) is None
    assert sector_share_pct(20, 100) == 20
    assert sector_share_pct(20, 0) is None


def test_track_a_filenames_are_version_aware():
    current = parse_ieso_report_filename("PUB_Adequacy3.xml")
    dated = parse_ieso_report_filename("PUB_Adequacy3_20260825.xml")
    versioned = parse_ieso_report_filename("PUB_Adequacy3_20260825_v12.xml")
    fsa = parse_ieso_report_filename("PUB_HourlyConsumptionByFSA_202604_v1.zip")
    industrial = parse_ieso_report_filename("PUB_IndustrLoadBySector_202601.xml")
    assert current and current.is_current_pointer
    assert dated and dated.datestamp == date(2026, 8, 25)
    assert versioned and versioned.publisher_version == 12
    assert dated.filename_stem == versioned.filename_stem
    assert fsa and fsa.datestamp == date(2026, 4, 1)
    assert industrial and industrial.datestamp == date(2026, 1, 1)
