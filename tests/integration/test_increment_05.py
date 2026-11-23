from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from data_platform.commercial.oeb import OEB_SLUGS, certify_oeb_products
from data_platform.config import Settings, get_settings
from data_platform.db import session_scope
from data_platform.governance.zero_semantics import UNKNOWN_ZERO_ORIGIN
from data_platform.ingestion.sources.oeb.catalog_parser import parse_oeb_detail, parse_oeb_inventory
from data_platform.ingestion.sources.oeb.catalog_service import persist_oeb_catalog
from data_platform.master_data.resolution import MATCHED, UNMATCHED
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.canonical import CanonicalProduct, SourceFieldMapping
from data_platform.models.forecast import SourceReportVersion
from data_platform.models.oeb import (
    CuratedOebBenchmark,
    CuratedOebCustomerConnection,
    CuratedOebDemandConsumption,
    CuratedOebDistributorProfile,
    CuratedOebReliability,
    StandardizedOebRrrObservation,
)
from data_platform.models.organization import OrganizationResolution
from data_platform.models.source import RawArtifact
from data_platform.orchestration.oeb_capture import OebRrrCapturePipeline
from tests.conftest import FIXTURES, isolated_database_url, read_fixture
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration

PROFILE = "energy.ontario.electricity_distributor_profile"
CUSTOMERS = "energy.ontario.distributor_customer_connection_intelligence"
DEMAND = "energy.ontario.distributor_demand_consumption_intelligence"
BENCHMARK = "energy.ontario.distributor_performance_benchmark_data"


def _xml_212(*, year: int, customers: int, connections: int, name: str = "Toronto Hydro-Electric System Limited") -> bytes:
    return f"""<?xml version="1.0"?>
<dataroot xmlns:od="urn:schemas-microsoft-com:officedata">
  <ED_x0020_212>
    <Current_Company_Name>{name}</Current_Company_Name>
    <Historical_Company_Name>{name}</Historical_Company_Name>
    <Year>{year}</Year>
    <Rate_Class>Residential</Rate_Class>
    <Customer_or_Connections>Customers</Customer_or_Connections>
    <Total_Customers_or_Connections>{customers}</Total_Customers_or_Connections>
  </ED_x0020_212>
  <ED_x0020_212>
    <Current_Company_Name>{name}</Current_Company_Name>
    <Historical_Company_Name>{name}</Historical_Company_Name>
    <Year>{year}</Year>
    <Rate_Class>Residential</Rate_Class>
    <Customer_or_Connections>Connections</Customer_or_Connections>
    <Total_Customers_or_Connections>{connections}</Total_Customers_or_Connections>
  </ED_x0020_212>
</dataroot>
""".encode("utf-8")


def _xml_2154(*, year: int) -> bytes:
    return f"""<?xml version="1.0"?>
<dataroot>
  <Demand_x0020_and_x0020_Revenue>
    <Current_Company_Name>Toronto Hydro-Electric System Limited</Current_Company_Name>
    <Historical_Company_Name>Toronto Hydro-Electric System Limited</Historical_Company_Name>
    <Year>{year}</Year>
    <Customer_or_Connections>Customers</Customer_or_Connections>
    <Rate_Class_-_Generic>Residential</Rate_Class_-_Generic>
    <Annual_Billings_-_USoA_4080_-_Dollars>10</Annual_Billings_-_USoA_4080_-_Dollars>
    <Metered_Consumption_in_kWh_>{1000 * year}</Metered_Consumption_in_kWh_>
    <Demand_in_kW>50</Demand_in_kW>
  </Demand_x0020_and_x0020_Revenue>
</dataroot>
""".encode("utf-8")


def _xml_2155(*, year: int) -> bytes:
    return f"""<?xml version="1.0"?>
<dataroot>
  <UtilChar>
    <Current_Company_Name>Toronto Hydro-Electric System Limited</Current_Company_Name>
    <Historical_Company_Name>Toronto Hydro-Electric System Limited</Historical_Company_Name>
    <Year>{year}</Year>
    <Winter_Peak_Load_With_Embedded_Generation_-_kW>100</Winter_Peak_Load_With_Embedded_Generation_-_kW>
    <Average_Peak_Load_With_Embedded_Generation_-_kW>80</Average_Peak_Load_With_Embedded_Generation_-_kW>
    <Average_Load_Factor_With_Embedded_Generation_-_Percentage>0</Average_Load_Factor_With_Embedded_Generation_-_Percentage>
  </UtilChar>
</dataroot>
""".encode("utf-8")


def _xml_2142(*, year: int) -> bytes:
    return f"""<?xml version="1.0"?>
<dataroot>
  <Reliability>
    <Current_Company_Name>Toronto Hydro-Electric System Limited</Current_Company_Name>
    <Historical_Company_Name>Toronto Hydro-Electric System Limited</Historical_Company_Name>
    <Year>{year}</Year>
    <Cause_of_Interruption>Tree Contacts</Cause_of_Interruption>
    <Total_Number_of_Interruptions>40</Total_Number_of_Interruptions>
    <Total_Number_of_Customer_Interruptions>400</Total_Number_of_Customer_Interruptions>
    <Total_Number_of_Customer-Hours_of_Interruptions>800</Total_Number_of_Customer-Hours_of_Interruptions>
    <Total_SAIFI>1.2</Total_SAIFI>
    <Total_SAIDI>2.4</Total_SAIDI>
  </Reliability>
  <Reliability>
    <Current_Company_Name>Toronto Hydro-Electric System Limited</Current_Company_Name>
    <Historical_Company_Name>Toronto Hydro-Electric System Limited</Historical_Company_Name>
    <Year>{year}</Year>
    <Cause_of_Interruption>Total</Cause_of_Interruption>
    <Total_Number_of_Interruptions>100</Total_Number_of_Interruptions>
    <Total_Number_of_Customer_Interruptions>1000</Total_Number_of_Customer_Interruptions>
    <Total_Number_of_Customer-Hours_of_Interruptions>2000</Total_Number_of_Customer-Hours_of_Interruptions>
    <Total_SAIFI>1.2</Total_SAIFI>
    <Total_SAIDI>2.4</Total_SAIDI>
  </Reliability>
</dataroot>
""".encode("utf-8")


def _xml_2141(*, year: int) -> bytes:
    return f"""<?xml version="1.0"?>
<dataroot>
  <SQ>
    <Current_Company_Name_>Toronto Hydro-Electric System Limited</Current_Company_Name_>
    <Historical_Company_Name>Toronto Hydro-Electric System Limited</Historical_Company_Name>
    <Year>{year}</Year>
    <Low_Voltage_Connections_-_Percentage>98.5</Low_Voltage_Connections_-_Percentage>
    <Telephone_Accessibility_-_Percentage>90</Telephone_Accessibility_-_Percentage>
  </SQ>
</dataroot>
""".encode("utf-8")


def _catalog():
    inventory = parse_oeb_inventory(read_fixture("oeb_open_data.html").decode("utf-8"))
    details_dir = FIXTURES / "oeb_details"
    for item in inventory:
        path = details_dir / f"{item.detail_path}.html"
        if path.exists():
            parse_oeb_detail(path.read_text(encoding="utf-8"), item)
    return inventory


def _seed(tmp_path: Path) -> Settings:
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    with session_scope(settings) as session:
        seed_registry(session)
        persist_oeb_catalog(session, _catalog(), content_hash="oeb-05-test")
        seed_semantic_layer(session)
    return settings


def _write_year_files(root: Path, adapter: str, payload_for_year) -> None:
    for folder, year in (("2024-2", 2024), ("2023", 2023), ("2022", 2022)):
        path = root / adapter / "rrr" / folder
        path.mkdir(parents=True, exist_ok=True)
        (path / f"{adapter}.xml").write_bytes(payload_for_year(year=year))


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_increment_05_oeb_wave1_products_and_governance(tmp_path: Path):
    settings = _seed(tmp_path)
    sources = tmp_path / "rrr"
    _write_year_files(sources, "oeb-rrr-212", lambda year: _xml_212(year=year, customers=100 + (year - 2022) * 10, connections=110 + (year - 2022) * 10))
    unknown_dir = sources / "oeb-rrr-212" / "rrr" / "2024-2"
    unknown_dir.mkdir(parents=True, exist_ok=True)
    (unknown_dir / "unknown.xml").write_bytes(_xml_212(year=2024, customers=1, connections=1, name="Completely Unknown Utility Inc."))
    _write_year_files(sources, "oeb-rrr-2154", _xml_2154)
    _write_year_files(sources, "oeb-rrr-2155", _xml_2155)
    _write_year_files(sources, "oeb-rrr-2142", _xml_2142)
    _write_year_files(sources, "oeb-rrr-2141", _xml_2141)

    with session_scope(settings) as session:
        pipeline = OebRrrCapturePipeline(session, settings=settings)
        first = pipeline.run("oeb-rrr-212", local_path=str(sources / "oeb-rrr-212"), limit=1)
        assert first.ingest_success == 1
        pipeline.run("oeb-rrr-212", local_path=str(sources / "oeb-rrr-212"))
        for adapter in ("oeb-rrr-2154", "oeb-rrr-2155", "oeb-rrr-2142", "oeb-rrr-2141"):
            pipeline.run(adapter, local_path=str(sources / adapter))
        assert session.scalar(select(func.count()).select_from(RawArtifact)) >= 1
        assert session.scalar(select(func.count()).select_from(SourceReportVersion)) >= 1
        again = pipeline.run("oeb-rrr-2154", local_path=str(sources / "oeb-rrr-2154"))
        assert again.known_files >= 1 or again.ingest_success == 0
        cert = certify_oeb_products(session)
        held = {slug: status for slug, status in cert.items() if status != "BETA"}
        assert not held, held
        zeros = session.scalars(
            select(StandardizedOebRrrObservation).where(
                StandardizedOebRrrObservation.zero_semantics == UNKNOWN_ZERO_ORIGIN
            )
        ).all()
        assert zeros
        assert all(row.publisher_transformation == "BLANK_TO_ZERO" for row in zeros)
        assert not any(
            row.zero_semantics == "REPORTED_ZERO" for row in session.scalars(select(StandardizedOebRrrObservation)).all()
        )
        assert session.scalars(
            select(OrganizationResolution).where(
                OrganizationResolution.source_publisher == "oeb",
                OrganizationResolution.status == UNMATCHED,
            )
        ).all()
        customers = session.scalars(
            select(CuratedOebCustomerConnection).where(CuratedOebCustomerConnection.resolution_status == MATCHED)
        ).all()
        assert {row.customer_or_connections for row in customers} >= {"Customers", "Connections"}
        demand = session.scalar(
            select(CuratedOebDemandConsumption).where(CuratedOebDemandConsumption.resolution_status == MATCHED)
        )
        assert demand.unit_consumption == "kWh"
        assert demand.unit_demand == "kW"
        assert demand.consumption_mwh == float(demand.consumption_kwh) / 1000.0
        rel = session.scalars(
            select(CuratedOebReliability).where(CuratedOebReliability.resolution_status == MATCHED)
        ).all()
        tree = next(row for row in rel if row.cause_of_interruption == "Tree Contacts" and row.reporting_year == 2024)
        assert abs(float(tree.cause_share_pct) - 40.0) < 0.01
        total = next(row for row in rel if (row.cause_of_interruption or "").casefold() == "total" and row.reporting_year == 2024)
        assert total.cause_share_pct is None
        assert float(tree.caidi) == 2.0
        bench = session.scalars(select(CuratedOebBenchmark)).all()
        assert bench
        assert all(row.metric_key not in {"score", "utility_score", "composite"} for row in bench)
        mappings = session.scalars(select(SourceFieldMapping).where(SourceFieldMapping.publisher == "oeb")).all()
        assert mappings and all(row.verification_status == "VERIFIED" for row in mappings)
        o01 = session.scalar(select(CanonicalProduct).where(CanonicalProduct.code == "O01"))
        assert o01.commercial_exposed is False
        assert session.scalar(select(func.count()).select_from(CuratedOebDistributorProfile)) >= 53

    get_settings.cache_clear()
    from apps.api.main import app

    client = TestClient(app)
    paid = {"X-API-Key": settings.dev_api_key_paid}
    catalog = client.get("/api/v1/products")
    slugs = [item["slug"] for item in catalog.json()["data"]]
    assert PROFILE in slugs
    assert "energy.ontario.electricity_distributor_intelligence" not in slugs
    for slug in OEB_SLUGS:
        detail = client.get(f"/api/v1/products/{slug}")
        assert detail.status_code == 200
        assert detail.json()["lifecycle"] == "BETA"
        data = client.get(f"/api/v1/products/{slug}/data", params={"limit": 5})
        assert data.status_code == 200
        assert data.json()["data"]
        csv_resp = client.get(f"/api/v1/products/{slug}/download", params={"format": "csv"}, headers=paid)
        assert csv_resp.status_code == 200, csv_resp.text[:500]
        parquet_resp = client.get(f"/api/v1/products/{slug}/download", params={"format": "parquet"}, headers=paid)
        assert parquet_resp.status_code == 200, parquet_resp.text[:500]
    cust = client.get(f"/api/v1/products/{CUSTOMERS}/data", params={"limit": 20}).json()["data"]
    assert any(row.get("customer_or_connections") == "Customers" for row in cust)
    assert any(row.get("customer_or_connections") == "Connections" for row in cust)
    demand_body = client.get(f"/api/v1/products/{DEMAND}/data", params={"limit": 5}).json()["data"]
    assert "unit_consumption" in demand_body[0]
    bench_body = client.get(f"/api/v1/products/{BENCHMARK}/data", params={"limit": 5}).json()["data"]
    assert "peer_median" in bench_body[0]
    assert "composite_score" not in bench_body[0]
    assert client.get("/api/v1/oeb").status_code in {404, 405}
    assert client.get("/api/v1/products/energy.ontario.electricity_distributor_intelligence").status_code == 404
    admin = {"X-API-Key": settings.dev_api_key_admin}
    snap = client.get("/internal/v1/admin/oeb-productization", headers=admin)
    assert snap.status_code == 200
    assert snap.json()["products"]
