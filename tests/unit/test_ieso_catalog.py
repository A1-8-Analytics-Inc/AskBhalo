from collections import Counter

from data_platform.ingestion.sources.ieso.catalog_parser import parse_ieso_directory
from data_platform.ingestion.sources.ieso.catalog_service import _diff
from data_platform.metadata.glossary import resolve_label
from tests.conftest import FIXTURES, read_fixture


def test_discovers_directory_reports_without_duplicating_featured():
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    datasets = parse_ieso_directory(html)
    assert len(datasets) >= 80
    keys = [item.identity_key for item in datasets]
    assert len(keys) == len(set(keys))
    titles = {item.title for item in datasets}
    assert "Real-time Totals Report (Ontario and Market Demand)" in titles
    assert "Day-ahead Totals Report" in titles
    assert "Hourly Electricity Consumption Data" in titles
    categories = Counter(item.category for item in datasets)
    for name in ("Demand", "Supply", "Price", "System Adequacy", "Operating Reserve", "Transmission", "Archive"):
        assert categories[name] >= 1, name
    assert "Featured Reports" not in categories


def test_same_report_in_two_subject_tabs_is_one_dataset():
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    datasets = parse_ieso_directory(html)
    realtime = [item for item in datasets if "Real-time Totals" in item.title]
    assert len(realtime) == 1
    assert realtime[0].identity_key != "ieso:dir:Demand"
    assert "RealtimeTotals" in realtime[0].identity_key or "realtimetotals" in realtime[0].identity_key.lower()
    assert any(item.startswith("also_listed:") for item in realtime[0].extra_links)


def test_archive_and_related_historical_are_classified():
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    datasets = parse_ieso_directory(html)
    archived = [item for item in datasets if item.source_status == "archived"]
    assert archived
    historical = [item for item in datasets if item.identity_key == "ieso:dir:Demand"]
    assert historical
    assert historical[0].source_status == "historical"


def test_unknown_frequency_is_explicit_when_range_is_retention():
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    datasets = parse_ieso_directory(html)
    unknown = [item for item in datasets if item.report_frequency == "unknown"]
    assert unknown, "frequency must stay unknown when IESO does not publish it"


def test_change_detection_types():
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    datasets = parse_ieso_directory(html)
    sample = next(item for item in datasets if "Real-time Totals" in item.title)

    class Record:
        name = sample.title
        description = sample.description
        public_report_base_url = sample.public_report_base_url
        catalog_fingerprint = sample.fingerprint()
        source_format = sample.formats[0] if sample.formats else "xml"
        historical_start = "2002"
        topic = "demand"
        source_status = "current"

    record = Record()
    assert _diff(record, sample) == []
    record.name = "Old Totals Title"
    sample_changed = sample
    diffs = {item[0] for item in _diff(record, sample_changed)}
    assert "RENAMED_DATASET" in diffs
    record.name = sample.title
    record.source_status = "archived"
    record.catalog_fingerprint = "stale"
    diffs = {item[0] for item in _diff(record, sample)}
    assert "REACTIVATED" in diffs or "UNKNOWN_CHANGE" in diffs


def test_synonym_resolution_is_typed():
    assert resolve_label("FSA")["preferred_term"] == "Forward Sortation Area"
    assert resolve_label("FSA")["relation_type"] == "ABBREVIATION"
    assert resolve_label("Ontario Load")["preferred_term"] == "Ontario Demand"
    assert resolve_label("Ontario Load")["relation_type"] == "LEGACY_TERM"
    assert resolve_label("Power Demand")["relation_type"] == "CLOSE"
    assert resolve_label("OR")["preferred_term"] == "Operating Reserve"
    assert resolve_label("unrelated widget") is None


def test_fixture_exists():
    assert (FIXTURES / "ieso_data_directory.html").exists()
