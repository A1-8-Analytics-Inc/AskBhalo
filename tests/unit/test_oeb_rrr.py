from data_platform.ingestion.sources.oeb.rrr_fields import normalize_rate_class_label
from data_platform.ingestion.sources.oeb.rrr_identity import encode_oeb_url, publication_identity
from data_platform.ingestion.sources.oeb.rrr_xml import parse_oeb_access_xml, parse_number
from data_platform.governance.zero_semantics import UNKNOWN_ZERO_ORIGIN, classify_published_zero, preserve_numeric


def test_republication_folder_is_first_class_identity():
    current = publication_identity("https://www.oeb.ca/documents/opendata/rrr/2024-2/ED 2.1.2 Customers & Connections.xml")
    archive = publication_identity("https://www.oeb.ca/documents/opendata/rrr/2023/2.1.2 Customers and Connections.xml")
    assert current.publication_folder == "2024-2"
    assert current.republication_sequence == 2
    assert current.source_file_identity.startswith("2024-2/")
    assert archive.publication_folder == "2023"
    assert archive.republication_sequence == 1
    local = publication_identity(r"C:/data/rrr/adapter/rrr/2024-2/file.xml")
    assert local.publication_folder == "2024-2"
    assert local.republication_sequence == 2


def test_encode_oeb_url_encodes_spaces_once():
    url = "https://www.oeb.ca/documents/opendata/rrr/2024-2/ED 2.1.2 Customers & Connections.xml"
    encoded = encode_oeb_url(url)
    assert " " not in encoded.split("://", 1)[1].split("/", 1)[1]


def test_access_xml_uses_live_element_names():
    payload = b"""<?xml version="1.0"?>
<dataroot xmlns:od="urn:schemas-microsoft-com:officedata">
  <ED_x0020_212>
    <Current_Company_Name>Toronto Hydro-Electric System Limited</Current_Company_Name>
    <Historical_Company_Name>Toronto Hydro-Electric System Limited</Historical_Company_Name>
    <Year>2024</Year>
    <Rate_Class>Residential</Rate_Class>
    <Customer_or_Connections>Customers</Customer_or_Connections>
    <Total_Customers_or_Connections>100</Total_Customers_or_Connections>
  </ED_x0020_212>
</dataroot>
"""
    doc = parse_oeb_access_xml(payload, source_url="https://www.oeb.ca/documents/opendata/rrr/2024-2/file.xml")
    assert doc.records
    assert "Total_Customers_or_Connections" in doc.records[0].fields
    assert doc.records[0].republication_sequence == 2
    assert parse_number("1,234.5") == 1234.5


def test_rate_class_synonyms_are_exact_not_fuzzy():
    assert normalize_rate_class_label("GS < 50 kW") == "General Service < 50 kW"
    assert normalize_rate_class_label("Residential") == "Residential"
    assert normalize_rate_class_label("Invented Confidential Tariff") == "Invented Confidential Tariff"


def test_blank_to_zero_is_unknown_origin_not_reported_zero():
    assert classify_published_zero(publisher_blank_to_zero=True) == UNKNOWN_ZERO_ORIGIN
    assert preserve_numeric(0, publisher_blank_to_zero=True) == 0
    assert preserve_numeric(0, publisher_blank_to_zero=True) is not None
