import csv
import io
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from data_platform.config import Settings, get_settings
from data_platform.db import session_scope
from data_platform.ingestion.sources.ieso.catalog_parser import parse_ieso_directory
from data_platform.ingestion.sources.ieso.catalog_service import persist_catalog
from data_platform.ingestion.sources.ieso.time_model import hour_ending_to_intervals
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.curated import CuratedElectricityDemandHourly
from data_platform.orchestration.ephemeral_capture import EphemeralCapturePipeline
from data_platform.orchestration.pipeline import IngestionPipeline
from tests.conftest import isolated_database_url, read_fixture
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration

PRODUCT = "energy.ontario.electricity_demand"
PUBLIC_DATA = f"/api/v1/products/{PRODUCT}/data"
PUBLIC_DOWNLOAD = f"/api/v1/products/{PRODUCT}/download"
INTERNAL_DATA = f"/api/v1/data-products/{PRODUCT}/data"


def _seed(tmp_path: Path) -> Settings:
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    discovered = parse_ieso_directory(html)
    with session_scope(settings) as session:
        seed_registry(session)
        persist_catalog(session, discovered, content_hash="inc031-test")
        seed_semantic_layer(session)
    fixture = tmp_path / "valid.csv"
    fixture.write_bytes(read_fixture("ieso_demand_valid.csv"))
    with session_scope(settings) as session:
        IngestionPipeline(session, settings=settings).run("ieso-demand", local_path=str(fixture))
        template = session.scalars(select(CuratedElectricityDemandHourly).limit(1)).first()
        assert template is not None
        for market_date in (date(2010, 1, 1), date(2026, 8, 20)):
            intervals = hour_ending_to_intervals(market_date, 1)
            session.add(
                CuratedElectricityDemandHourly(
                    observation_id=uuid.uuid4(),
                    jurisdiction_code=template.jurisdiction_code,
                    geography_id=template.geography_id,
                    market_date=market_date,
                    hour_ending=1,
                    interval_start_local=intervals["interval_start_local"],
                    interval_end_local=intervals["interval_end_local"],
                    interval_start_utc=intervals["interval_start_utc"],
                    interval_end_utc=intervals["interval_end_utc"],
                    timezone=template.timezone,
                    ontario_demand_mw=template.ontario_demand_mw,
                    market_demand_mw=template.market_demand_mw,
                    source_dataset_id=template.source_dataset_id,
                    source_ingestion_id=template.source_ingestion_id,
                    source_record_reference=f"test-{market_date.isoformat()}",
                    data_product_version=template.data_product_version,
                    quality_status=template.quality_status,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                )
            )
        da_dir = tmp_path / "da"
        da_dir.mkdir()
        (da_dir / "PUB_DATotals_20260825.xml").write_bytes(read_fixture("ieso_da_totals.xml"))
        pd_dir = tmp_path / "pd"
        pd_dir.mkdir()
        (pd_dir / "PUB_PredispTotals_20260825.xml").write_bytes(read_fixture("ieso_pd_totals_run1.xml"))
        pipeline = EphemeralCapturePipeline(session, settings=settings)
        pipeline.run("ieso-dayahead", local_path=str(da_dir))
        pipeline.run("ieso-predispatch", local_path=str(pd_dir))
    return settings


def _client() -> TestClient:
    get_settings.cache_clear()
    from apps.api.main import app

    return TestClient(app)


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_commercial_data_download_metrics_and_entitlements(tmp_path: Path):
    settings = _seed(tmp_path)
    client = _client()
    paid = {"X-API-Key": settings.dev_api_key_paid}
    free_key = {"X-API-Key": settings.dev_api_key_free}
    admin = {"X-API-Key": settings.dev_api_key_admin}

    catalog = client.get("/api/v1/products")
    assert catalog.status_code == 200
    catalog_ids = [item["id"] for item in catalog.json()["data"]]
    assert catalog_ids[0] == PRODUCT
    assert len(catalog_ids) == 38
    assert PRODUCT in catalog_ids
    detail = client.get(f"/api/v1/products/{PRODUCT}")
    assert detail.status_code == 200
    assert "granularities" in detail.json()
    assert "attribution" in detail.json()
    assert "Day-Ahead" not in detail.json()["description"]
    assert "Pre-dispatch" not in detail.json()["description"]

    actual = client.get(PUBLIC_DATA, params={"granularity": "hourly", "limit": 50}, headers=paid)
    assert actual.status_code == 200
    body = actual.json()
    assert body["product"] == "Ontario Electricity Demand"
    assert body["product_id"] == PRODUCT
    assert body["granularity"] == "hourly"
    assert "view" not in body
    assert body["access"]["history_limit_years"] == 5
    assert "plan" not in body.get("access", {})
    assert body["data"]
    row = body["data"][0]
    assert set(row) <= {"timestamp", "ontario_demand_mw", "market_demand_mw", "quality_status"}
    assert "timestamp" in row
    assert "source_record_reference" not in row
    assert "capture_run_id" not in row
    assert "market_date" not in row
    timestamps = {item["timestamp"] for item in body["data"]}
    assert not any("2010-01-01" in value for value in timestamps)

    daily = client.get(
        PUBLIC_DATA,
        params={"granularity": "daily", "fields": "date,average_demand_mw,peak_demand_mw"},
        headers=paid,
    )
    assert daily.status_code == 200
    daily_row = daily.json()["data"][0]
    assert set(daily_row) == {"date", "average_demand_mw", "peak_demand_mw"}

    public_forecast = client.get(PUBLIC_DATA, params={"view": "forecast"}, headers=paid)
    assert public_forecast.status_code == 200
    assert "forecast_stage" not in (public_forecast.json()["data"][0] if public_forecast.json()["data"] else {})

    assert client.get(f"/api/v1/products/{PRODUCT}/schema").status_code == 404
    assert client.get(f"/api/v1/products/{PRODUCT}/metrics").status_code == 404
    assert client.get(f"/api/v1/products/{PRODUCT}/provenance").status_code == 404
    assert client.get(f"/api/v1/products/{PRODUCT}/analytics/demand-trends").status_code == 404

    forecast = client.get(INTERNAL_DATA, params={"view": "forecast", "limit": 50}, headers=admin)
    assert forecast.status_code == 200
    fbody = forecast.json()
    assert fbody["view"] == "forecast"
    assert fbody["data"]
    frow = fbody["data"][0]
    assert set(frow) >= {
        "target_timestamp",
        "forecast_issue_timestamp",
        "forecast_horizon_hours",
        "forecast_stage",
        "forecast_value_mw",
        "metric",
        "geography",
        "quality_status",
    }
    stages = {item["forecast_stage"] for item in fbody["data"]}
    assert stages <= {"DAY_AHEAD", "INTRADAY"}
    assert "PRE_DISPATCH" not in stages
    assert "source_file_name" not in frow
    assert "forecast_id" not in frow

    download = client.get(PUBLIC_DOWNLOAD, params={"format": "csv", "granularity": "hourly"}, headers=paid)
    assert download.status_code == 200
    assert "text/csv" in download.headers["content-type"]
    parsed = list(csv.DictReader(io.StringIO(download.text)))
    assert parsed
    assert "timestamp" in parsed[0]
    assert "ontario_demand_mw" in parsed[0]
    assert "source_record_reference" not in parsed[0]
    parquet = client.get(PUBLIC_DOWNLOAD, params={"format": "parquet"}, headers=paid)
    assert parquet.status_code == 200

    metrics = client.get(f"/api/v1/data-products/{PRODUCT}/metrics", headers=admin)
    assert metrics.status_code == 200
    slugs = {item["slug"] for item in metrics.json()["data"]}
    assert "forecast_error_mw" not in slugs
    draft = client.get(f"/api/v1/data-products/{PRODUCT}/metrics/forecast_error_mw", headers=admin)
    assert draft.status_code == 404

    trends = client.get(f"/api/v1/data-products/{PRODUCT}/analytics/demand-trends", headers=admin)
    assert trends.status_code == 200

    free_too_old = client.get(PUBLIC_DATA, params={"start_date": "2025-01-01"}, headers=free_key)
    assert free_too_old.status_code == 403
    assert free_too_old.json()["detail"]["plan"] == "FREE"

    anonymous_too_old = client.get(
        PUBLIC_DATA,
        params={"start_date": "2025-01-01"},
        headers={"X-Ask-Bhalo-Access-Tier": "PAID"},
    )
    assert anonymous_too_old.status_code == 403
    assert anonymous_too_old.json()["detail"]["plan"] == "FREE"

    query_spoof = client.get(PUBLIC_DATA, params={"start_date": "2025-01-01", "access_tier": "PAID"})
    assert query_spoof.status_code == 403

    paid_recent = client.get(PUBLIC_DATA, params={"start_date": "2025-01-01", "end_date": "2025-01-02"}, headers=paid)
    assert paid_recent.status_code == 200
    paid_too_old = client.get(PUBLIC_DATA, params={"start_date": "2018-01-01"}, headers=paid)
    assert paid_too_old.status_code == 403
    assert paid_too_old.json()["detail"]["plan"] == "PAID"

    recent = client.get(PUBLIC_DATA, params={"start_date": "2026-08-01", "end_date": "2026-08-25"})
    assert recent.status_code == 200
    assert recent.json()["access"]["history_limit_years"] == 1
    assert all("2026-08-20" in item["timestamp"] for item in recent.json()["data"])

    download_blocked = client.get(
        PUBLIC_DOWNLOAD,
        params={"format": "csv", "start_date": "2010-01-01"},
        headers=free_key,
    )
    assert download_blocked.status_code == 403

    with session_scope(settings) as session:
        retained = session.scalar(
            select(func.count())
            .select_from(CuratedElectricityDemandHourly)
            .where(CuratedElectricityDemandHourly.market_date == date(2010, 1, 1))
        )
        assert retained == 1

    assert client.get("/api/v1/sources/ieso", headers=paid).status_code == 403
    assert client.get("/internal/v1/sources/ieso").status_code == 401
    ieso = client.get("/api/v1/sources/ieso", headers=admin)
    assert ieso.status_code == 200
    internal = client.get("/internal/v1/sources/ieso", headers=admin)
    assert internal.status_code == 200
    assets = client.get(f"/api/v1/data-products/{PRODUCT}/assets", headers=admin)
    assert assets.status_code == 200
    glossary = client.get("/api/v1/governance/glossary/resolve", params={"q": "FSA"}, headers=admin)
    assert glossary.status_code == 200
    health = client.get(f"/api/v1/data-products/{PRODUCT}/health", headers=admin)
    assert health.status_code == 200
    assert "product_health" in health.json()

    unknown = client.get(PUBLIC_DATA, headers={"X-API-Key": "totally-invalid"})
    assert unknown.status_code == 401
