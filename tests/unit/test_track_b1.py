from data_platform.ingestion.sources.ieso.ieso_report_listing import parse_ieso_report_filename
from data_platform.ingestion.sources.ieso.tx_limits_parser import (
    capacity_reduction_mw,
    capacity_reduction_pct,
    negative_reduction_flag,
    parse_tx_limits_xml,
    remaining_capability_pct,
)


def test_capacity_reduction_is_not_clamped():
    assert capacity_reduction_mw(1000, 800) == 200
    assert capacity_reduction_mw(800, 1000) == -200
    assert capacity_reduction_mw(None, 800) is None
    assert negative_reduction_flag(-10) == "SOURCE_OR_SEMANTIC_EXCEPTION"
    assert negative_reduction_flag(10) is None


def test_zero_denominator_is_null():
    assert capacity_reduction_pct(50, 0) is None
    assert remaining_capability_pct(80, 0) is None
    assert remaining_capability_pct(80, 100) == 80.0
    assert capacity_reduction_pct(25, 100) == 25.0


def test_b1_filename_grammar():
    dated = parse_ieso_report_filename("PUB_TxLimitsOutage0to2Days_20260826_v3.xml")
    assert dated is not None
    assert dated.datestamp.isoformat() == "2026-08-26"
    assert dated.publisher_version == 3
    pointer = parse_ieso_report_filename("PUB_TTDC-PeakSystemDemand-Prelim.html")
    assert pointer is not None
    assert pointer.is_current_pointer


def test_tx_limits_parser_reads_operating_limit():
    payload = b"""<?xml version="1.0"?>
<Document xmlns="http://www.ieso.ca/schema">
  <DocHeader><CreatedAt>2026-08-26T00:07:00</CreatedAt></DocHeader>
  <DocBody>
    <DateRangeStart>2026-08-26</DateRangeStart>
    <DateRangeEnd>2026-09-29</DateRangeEnd>
    <TransmissionFacilityData>
      <TransmissionFacility>Internal</TransmissionFacility>
      <InterfaceData>
        <InterfaceName>Flow Away From Bruce Complex and Wind [FABCW]</InterfaceName>
        <IssueDate>2019-01-11T12:45:31</IssueDate>
        <StartDate>2026-08-26T00:00:00</StartDate>
        <EndDate>2026-08-28T23:59:00</EndDate>
        <OperatingLimit>7500</OperatingLimit>
        <Comments>All In Service</Comments>
      </InterfaceData>
    </TransmissionFacilityData>
  </DocBody>
</Document>
"""
    parsed = parse_tx_limits_xml(payload, source_family="all_in_service")
    assert parsed.outage_horizon == "ALL_IN_SERVICE"
    assert parsed.rows[0]["interface_code"] == "FABCW"
    assert parsed.rows[0]["operating_limit_mw"] == 7500
