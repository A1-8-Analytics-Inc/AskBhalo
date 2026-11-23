from datetime import date, datetime

from data_platform.entitlement.engine import evaluate_history_window, history_years_for_tier
from data_platform.forecast import absolute_error_mw, error_is_publishable, signed_error_mw, signed_percentage_error
from data_platform.ingestion.sources.ieso.time_model import EST
from data_platform.ingestion.sources.ieso.totals_listing import parse_publisher_filename, parse_report_directory, xml_artifacts
from data_platform.ingestion.sources.ieso.totals_parser import forecast_horizon, parse_totals_xml
from data_platform.models.forecast import MetricComparability
from data_platform.quality.product_semantics import coverage_from_assets
from tests.conftest import read_fixture


def test_parse_day_ahead_xml():
    parsed = parse_totals_xml(read_fixture("ieso_da_totals.xml"))
    assert parsed.report_kind == "DAY_AHEAD"
    assert parsed.delivery_date == date(2026, 8, 25)
    assert len(parsed.hours) == 2
    assert parsed.hours[0]["total_load_mw"] == 16600
    assert "Ontario Demand" not in parsed.hours[0]["quantities"]
    assert parsed.hours[0]["hour_ending"] == 1


def test_parse_predispatch_xml():
    parsed = parse_totals_xml(read_fixture("ieso_pd_totals_run1.xml"))
    assert parsed.report_kind == "PRE_DISPATCH"
    assert parsed.hours[0]["total_load_mw"] == 17600
    assert "Total Dispatchable Load Scheduled OFF" in parsed.hours[0]["quantities"]


def test_parse_realtime_xml_has_ontario_demand_and_total_load():
    parsed = parse_totals_xml(read_fixture("ieso_rt_totals.xml"))
    assert parsed.report_kind == "REAL_TIME"
    assert parsed.delivery_hour == 14
    assert len(parsed.intervals) == 2
    first = parsed.intervals[0]
    assert first["ontario_demand_mw"] == 17900
    assert first["total_load_mw"] == 18890
    assert first["ontario_demand_mw"] != first["total_load_mw"]
    assert first["interval_number"] == 1


def test_filename_versions_are_distinct_artifacts():
    plain = parse_publisher_filename("PUB_DATotals_20260825.xml")
    versioned = parse_publisher_filename("PUB_DATotals_20260825_v1.xml")
    assert plain is not None and versioned is not None
    assert plain.filename_stem == versioned.filename_stem
    assert plain.publisher_version is None
    assert versioned.publisher_version == 1
    assert plain.filename != versioned.filename


def test_realtime_filename_includes_hour():
    item = parse_publisher_filename("PUB_RealtimeTotals_2026072505_v12.xml")
    assert item is not None
    assert item.datestamp == date(2026, 7, 25)
    assert item.hour_ending == 5
    assert item.publisher_version == 12


def test_directory_listing_preserves_versions():
    html = read_fixture("ieso_da_directory.html").decode("utf-8")
    items = xml_artifacts(parse_report_directory(html, "https://reports-public.ieso.ca/public/DATotals/"))
    names = {item.filename for item in items}
    assert "PUB_DATotals.xml" in names
    assert "PUB_DATotals_20260825.xml" in names
    assert "PUB_DATotals_20260825_v1.xml" in names


def test_horizon_is_target_start_minus_issue():
    issue = datetime(2026, 8, 24, 12, 0, tzinfo=EST)
    target = datetime(2026, 8, 25, 0, 0, tzinfo=EST)
    minutes, hours = forecast_horizon(issue, target)
    assert hours == 12
    assert minutes == 720


def test_error_sign_convention():
    assert signed_error_mw(17000, 16500) == 500
    assert signed_error_mw(16000, 16500) == -500
    assert absolute_error_mw(16000, 16500) == 500
    assert signed_percentage_error(17000, 0) is None


def test_incomparable_metrics_block_error_publication():
    row = MetricComparability(
        comparability_status="APPROXIMATELY_COMPARABLE",
        rationale="Total Load is not Ontario Demand",
        transformation_approved=False,
    )
    assert error_is_publishable(row) is False
    row.comparability_status = "COMPARABLE_WITH_TRANSFORMATION"
    assert error_is_publishable(row) is False
    row.transformation_approved = True
    assert error_is_publishable(row) is True
    row.comparability_status = "EXACTLY_COMPARABLE"
    row.transformation_approved = False
    assert error_is_publishable(row) is True


def test_entitlement_windows():
    assert history_years_for_tier("FREE") == 1
    assert history_years_for_tier("PAID") == 5
    decision = evaluate_history_window(
        product_slug="energy.ontario.electricity_demand",
        tier="FREE",
        available_start=date(2002, 1, 1),
        available_end=date(2026, 8, 25),
        requested_start=date(2018, 1, 1),
        requested_end=date(2026, 8, 25),
        as_of=date(2026, 8, 25),
    )
    assert decision.permitted is False
    assert decision.entitled_history_start == date(2025, 8, 25)


class _Asset:
    def __init__(self, measurement_type, lifecycle, in_current_contract=True):
        self.measurement_type = measurement_type
        self.lifecycle = lifecycle
        self.in_current_contract = in_current_contract
        self.status = "published" if lifecycle == "ACTIVE" else "planned"


def test_activating_forecast_assets_extends_coverage_without_being_partial():
    assets = [
        _Asset("ACTUAL", "ACTIVE"),
        _Asset("FORECAST", "ACTIVE"),
        _Asset("FORECAST", "ACTIVE"),
        _Asset("ACTUAL", "PLANNED", False),
    ]
    assert coverage_from_assets(assets) == "EXTENDED"
