from collections import Counter

from data_platform.ingestion.sources.oeb.catalog_parser import (
    parse_oeb_detail,
    parse_oeb_inventory,
)
from data_platform.ingestion.sources.oeb.catalog_service import diff_oeb_catalog
from tests.conftest import FIXTURES, read_fixture


def test_discovers_inventory_without_hard_coded_count():
    html = read_fixture("oeb_open_data.html").decode("utf-8")
    datasets = parse_oeb_inventory(html)
    assert len(datasets) >= 1
    keys = [item.identity_key for item in datasets]
    assert len(keys) == len(set(keys))
    titles = {item.title for item in datasets}
    assert any("Applications before the OEB" == title for title in titles)
    assert any("Demand and Revenue" in title for title in titles)
    assert any("Utility Characteristics" in title for title in titles)
    frequencies = Counter(item.report_frequency for item in datasets)
    assert frequencies["daily"] >= 1
    assert frequencies["annually"] >= 1


def test_unknown_metadata_stays_unknown():
    html = read_fixture("oeb_open_data.html").decode("utf-8")
    datasets = parse_oeb_inventory(html)
    sample = next(item for item in datasets if "Applications" in item.title)
    assert sample.access_level is None
    assert sample.file_types == []
    assert sample.current_files == []


def test_detail_page_parses_current_and_archive_files():
    inventory = parse_oeb_inventory(read_fixture("oeb_open_data.html").decode("utf-8"))
    item = next(row for row in inventory if "2154-demand-and-revenue" in row.identity_key)
    detail = (FIXTURES / "oeb_details" / f"{item.detail_path}.html").read_text(encoding="utf-8")
    parse_oeb_detail(detail, item)
    assert item.file_types == ["xml"]
    assert item.access_level
    assert item.current_files
    assert item.archive_count >= 1
    assert item.archive_files[0].file_role == "ARCHIVE"
    assert item.archive_files[0].url != item.current_file_url
    assert item.historical_start_year == "2015"
    assert item.blank_to_zero is True
    assert "2024-2" in (item.current_files[0].publication_version or "")


def test_frequency_and_file_type_parsing():
    html = read_fixture("oeb_open_data.html").decode("utf-8")
    datasets = parse_oeb_inventory(html)
    monthly = [item for item in datasets if item.report_frequency == "monthly"]
    assert monthly
    mapping = next(item for item in datasets if "mapping-data" in item.identity_key)
    detail = (FIXTURES / "oeb_details" / f"{mapping.detail_path}.html").read_text(encoding="utf-8")
    parse_oeb_detail(detail, mapping)
    assert "zip" in mapping.file_types or "kmz" in mapping.file_types
    assert mapping.report_frequency == "as_needed"


def test_catalog_change_detection_types():
    inventory = parse_oeb_inventory(read_fixture("oeb_open_data.html").decode("utf-8"))
    item = next(row for row in inventory if "2154-demand-and-revenue" in row.identity_key)
    detail = (FIXTURES / "oeb_details" / f"{item.detail_path}.html").read_text(encoding="utf-8")
    parse_oeb_detail(detail, item)

    class Record:
        name = item.title
        description = item.description
        report_frequency = item.report_frequency
        current_file_url = item.current_file_url
        archive_count = item.archive_count
        source_format = "xml"
        catalog_fingerprint = item.fingerprint()
        last_publisher_update = item.last_publisher_update
        source_status = "current"
        productization_status = "catalogued"

    record = Record()
    assert diff_oeb_catalog(record, item) == []
    record.name = "Old title"
    types = {row[0] for row in diff_oeb_catalog(record, item)}
    assert "RENAMED_DATASET" in types
    record.name = item.title
    record.current_file_url = "https://example.invalid/old.xml"
    types = {row[0] for row in diff_oeb_catalog(record, item)}
    assert "FILE_CHANGED" in types
    record.current_file_url = item.current_file_url
    record.archive_count = item.archive_count - 1
    types = {row[0] for row in diff_oeb_catalog(record, item)}
    assert "ARCHIVE_ADDED" in types
    record.archive_count = item.archive_count
    record.report_frequency = "monthly"
    types = {row[0] for row in diff_oeb_catalog(record, item)}
    assert "FREQUENCY_CHANGED" in types
