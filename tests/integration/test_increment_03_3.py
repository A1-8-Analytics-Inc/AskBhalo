import io
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from data_platform.canonical.demand_forecast import relink_forecast_vintages
from data_platform.commercial.track_a import TRACK_A_SLUGS, certify_track_a_products
from data_platform.config import Settings, get_settings
from data_platform.db import session_scope
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.canonical import CanonicalProduct, ConsumerProduct, ProhibitedCalculation
from data_platform.models.catalog import DataProduct
from data_platform.models.forecast import CuratedDemandActualHourly, SourceReportVersion
from data_platform.models.geography import Geography
from data_platform.models.track_a import (
    CuratedDemandForecastHourlyVintage,
    CuratedFsaSmallCustomerHourly,
    CuratedIndustrialLoadSectorMonthly,
)
from data_platform.orchestration.track_a_capture import TrackACapturePipeline
from tests.conftest import isolated_database_url, read_fixture
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration

ONTARIO_DEMAND = "energy.ontario.electricity_demand"
PRODUCT_1 = "energy.ontario.average_demand_forecast_performance"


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
        archive.writestr("PUB_HourlyConsumptionByFSA_202604_v1.csv", csv)
    return buffer.getvalue()


def _seed(tmp_path: Path) -> Settings:
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    with session_scope(settings) as session:
        seed_registry(session)
        seed_semantic_layer(session)
    return settings


def _client() -> TestClient:
    get_settings.cache_clear()
    from apps.api.main import app

    return TestClient(app)


def _insert_complete_actual(session, market_date: date, hour: int, average: float, peak: float) -> None:
    geo = session.scalar(select(Geography).where(Geography.bhalo_id == "bhalo:geo:ca:on"))
    now = datetime.now(timezone.utc)
    session.add(
        CuratedDemandActualHourly(
            geography_id=geo.id,
            market_date=market_date,
            hour_ending=hour,
            interval_start_local=datetime(market_date.year, market_date.month, market_date.day, hour - 1, tzinfo=timezone.utc),
            interval_end_local=datetime(market_date.year, market_date.month, market_date.day, hour, tzinfo=timezone.utc),
            actual_average_demand_mw=average,
            actual_peak_demand_mw=peak,
            ontario_demand_mwh=average * 1,
            actual_interval_count=12,
            expected_interval_count=12,
            actual_completeness_status="COMPLETE",
            aggregation_status="PUBLISHABLE",
            quality_status="validated",
            publishable=True,
            created_at=now,
        )
    )


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_track_a_ingest_certify_and_commercial_contract(tmp_path: Path):
    settings = _seed(tmp_path)
    adequacy_dir = tmp_path / "adequacy"
    adequacy_dir.mkdir()
    (adequacy_dir / "PUB_Adequacy3_20260825.xml").write_bytes(read_fixture("ieso_adequacy.xml"))
    (adequacy_dir / "PUB_Adequacy3_20260825_v2.xml").write_bytes(read_fixture("ieso_adequacy_v2.xml"))
    industrial_dir = tmp_path / "industrial"
    industrial_dir.mkdir()
    (industrial_dir / "PUB_IndustrLoadBySector_202601.xml").write_bytes(read_fixture("ieso_industrial.xml"))
    (industrial_dir / "PUB_IndustrLoadBySector_202602.xml").write_bytes(read_fixture("ieso_industrial_feb.xml"))
    fsa_path = tmp_path / "PUB_HourlyConsumptionByFSA_202604_v1.zip"
    fsa_path.write_bytes(_fsa_zip())

    with session_scope(settings) as session:
        pipeline = TrackACapturePipeline(session, settings=settings)
        first = pipeline.run("ieso-adequacy", local_path=str(adequacy_dir))
        again = pipeline.run("ieso-adequacy", local_path=str(adequacy_dir))
        assert first.ingest_success == 2
        assert again.known_files == 2
        vintages = session.scalars(select(CuratedDemandForecastHourlyVintage)).all()
        assert len(vintages) == 4
        hour1 = [row for row in vintages if row.hour_ending == 1]
        assert len(hour1) == 2
        relink_forecast_vintages(session, date(2026, 8, 25), 1)
        sequenced = sorted(hour1, key=lambda row: row.forecast_created_at)
        assert sequenced[0].is_first_vintage is True
        assert sequenced[-1].is_latest_vintage is True
        assert sequenced[-1].is_last_pre_delivery is True
        versions = session.scalars(select(SourceReportVersion)).all()
        assert len({row.content_hash for row in versions if "Adequacy3" in row.source_file_name}) == 2
        _insert_complete_actual(session, date(2026, 8, 25), 1, 15100, 17950)
        _insert_complete_actual(session, date(2026, 8, 25), 2, 15000, 17750)
        pipeline.run("ieso-fsa", local_path=str(fsa_path))
        pipeline.run("ieso-industrial", local_path=str(industrial_dir))
        assert session.scalar(select(func.count()).select_from(CuratedFsaSmallCustomerHourly)) == 3
        industrial = session.scalars(select(CuratedIndustrialLoadSectorMonthly)).all()
        assert industrial
        dcl = next(row for row in industrial if row.aggregation_role == "DIRECTLY_CONNECTED_TOTAL")
        leaves = [row for row in industrial if row.aggregation_role == "LEAF_SECTOR" and row.year_month == "202601"]
        assert float(dcl.reported_load_mwh) != sum(float(row.reported_load_mwh) for row in leaves)
        assert all(row.sector_share_pct is None or row.aggregation_role == "LEAF_SECTOR" for row in industrial)
        cert = certify_track_a_products(session)
        assert cert[PRODUCT_1] == "BETA"
        assert cert["energy.ontario.fsa_small_customer_load_intelligence"] == "BETA"
        assert cert["energy.ontario.industrial_electricity_activity"] == "BETA"
        products = session.scalars(select(ConsumerProduct).where(ConsumerProduct.product_code.between(1, 6))).all()
        assert all(row.lifecycle == "BETA" for row in products)
        assert all(row.data_available and row.api_available and row.download_available for row in products)
        canonical = session.scalars(select(CanonicalProduct).order_by(CanonicalProduct.code)).all()
        codes = [row.code for row in canonical]
        assert [f"C0{i}" for i in range(1, 10)] == [code for code in codes if code.startswith("C")]
        assert "O01" in codes
        assert session.scalar(select(func.count()).select_from(DataProduct).where(DataProduct.commercial_visible.is_(True))) == 1
        prohibited = {row.key for row in session.scalars(select(ProhibitedCalculation)).all()}
        assert "da_total_load_rt_total_load_as_ontario_demand_forecast_error" in prohibited

    client = _client()
    catalog = client.get("/api/v1/products")
    assert catalog.status_code == 200
    body = catalog.json()
    assert body["summary"]["total_commercial_products"] == 38
    slugs = [item["slug"] for item in body["data"]]
    assert ONTARIO_DEMAND in slugs
    assert PRODUCT_1 in slugs
    detail = client.get(f"/api/v1/products/{PRODUCT_1}")
    assert detail.status_code == 200
    assert detail.json()["lifecycle"] == "BETA"
    assert detail.json()["data_available"] is True
    data = client.get(f"/api/v1/products/{PRODUCT_1}/data", params={"limit": 10, "vintage_selector": "LAST_PRE_DELIVERY"})
    assert data.status_code == 200
    rows = data.json()["data"]
    assert rows
    assert rows[0]["average_forecast_error_mw"] == rows[0]["actual_average_demand_mw"] - rows[0]["forecast_average_demand_mw"]
    peak = client.get("/api/v1/products/energy.ontario.peak_demand_forecast_performance/data", params={"limit": 10})
    assert peak.status_code == 200
    assert all(row.get("forecast_peak_demand_mw") is not None for row in peak.json()["data"])
    revision = client.get("/api/v1/products/energy.ontario.demand_forecast_revision_tracker/data", params={"vintage_selector": "ALL", "limit": 20})
    assert revision.status_code == 200
    assert any(row.get("forecast_created_at") for row in revision.json()["data"])
    download = client.get(f"/api/v1/products/{PRODUCT_1}/download", params={"format": "csv"})
    assert download.status_code == 200
    fsa = client.get("/api/v1/products/energy.ontario.fsa_small_customer_load_intelligence/data")
    assert fsa.status_code == 200
    assert any(row["geographic_area_code"] == "L6" for row in fsa.json()["data"])
    industrial = client.get("/api/v1/products/energy.ontario.industrial_electricity_activity/data")
    assert industrial.status_code == 200
    assert industrial.json()["semantic_caveat"]
    assert client.get("/api/v1/ieso/adequacy").status_code == 404
    assert client.get("/api/v1/fsa").status_code == 404
    assert client.get("/api/v1/industrial").status_code == 404
    from apps.api.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/products/{slug}/data" in paths
    assert "/api/v1/ieso/adequacy" not in paths
    assert "/api/v1/fsa" not in paths
