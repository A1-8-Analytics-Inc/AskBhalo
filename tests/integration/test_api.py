from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from data_platform.config import Settings, get_settings
from data_platform.db import session_scope
from data_platform.ingestion.sources.ieso.catalog_parser import parse_ieso_directory
from data_platform.ingestion.sources.ieso.catalog_service import persist_catalog
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.orchestration.pipeline import IngestionPipeline
from tests.conftest import isolated_database_url, read_fixture
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration


def _seed_platform(tmp_path: Path | None = None):
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path or Path("./storage"))
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    discovered = parse_ieso_directory(html)
    with session_scope(settings) as session:
        seed_registry(session)
        persist_catalog(session, discovered, content_hash="api-test-scan")
        seed_semantic_layer(session)
    return settings


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_health_and_product_catalog():
    _seed_platform()
    get_settings.cache_clear()
    from apps.api.main import app

    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    ready = client.get("/ready")
    assert ready.status_code == 200
    products = client.get("/api/v1/products")
    assert products.status_code == 200
    body = products.json()
    assert "data" in body
    assert client.get("/api/v1/data-products").status_code == 401
    admin = {"X-API-Key": Settings().dev_api_key_admin}
    internal = client.get("/api/v1/data-products", headers=admin)
    assert internal.status_code == 200


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_ieso_catalog_and_metrics_intelligence(tmp_path: Path):
    settings = _seed_platform(tmp_path)
    fixture = tmp_path / "valid.csv"
    fixture.write_bytes(read_fixture("ieso_demand_valid.csv"))
    with session_scope(settings) as session:
        IngestionPipeline(session, settings=settings).run("ieso-demand", local_path=str(fixture))
    get_settings.cache_clear()
    from apps.api.main import app

    client = TestClient(app)
    admin = {"X-API-Key": settings.dev_api_key_admin}
    assert client.get("/api/v1/sources/ieso").status_code == 401
    assert client.get("/api/v1/sources/ieso", headers={"X-API-Key": settings.dev_api_key_paid}).status_code == 403
    summary = client.get("/api/v1/sources/ieso", headers=admin)
    assert summary.status_code == 200
    payload = summary.json()
    assert payload["datasets_catalogued"] >= 80
    datasets = client.get("/api/v1/sources/ieso/datasets", headers=admin)
    assert datasets.status_code == 200
    assert datasets.json()["count"] >= 80
    metrics = client.get("/api/v1/metrics", headers=admin)
    assert metrics.status_code == 200
    slugs = {row["metric_slug"] for row in metrics.json()["data"]}
    assert "ontario_electricity_demand" in slugs
    detail = client.get("/api/v1/metrics/ontario_electricity_demand", headers=admin)
    assert detail.status_code == 200
    assert detail.json()["certification_status"] == "certified"
    assert "metric_health" in detail.json()
    lineage = client.get("/api/v1/metrics/ontario_electricity_demand/lineage", headers=admin)
    assert lineage.status_code == 200
    graph = client.get(
        "/api/v1/graph/neighborhood",
        params={"entity_type": "DataProduct", "entity_id": "energy.ontario.electricity_demand", "depth": 2},
        headers=admin,
    )
    assert graph.status_code == 200
    assert graph.json()["nodes"]
    assets = client.get("/api/v1/data-products/energy.ontario.electricity_demand/assets", headers=admin)
    assert assets.status_code == 200
    assert len(assets.json()["data"]) == 7
    glossary = client.get("/api/v1/governance/glossary/resolve", params={"q": "FSA"}, headers=admin)
    assert glossary.status_code == 200
    assert glossary.json()["preferred_term"] == "Forward Sortation Area"
    product_health = client.get("/api/v1/data-products/energy.ontario.electricity_demand/health", headers=admin)
    assert product_health.status_code == 200
    assert "product_health" in product_health.json()
    recon = client.get("/api/v1/data-products/energy.ontario.electricity_demand/reconciliation", headers=admin)
    assert recon.status_code == 200
    assert recon.json()["latest_ingestion"]["source_records_discovered"] == 48
    source_health = client.get("/api/v1/sources/datasets/hourly_ontario_market_demand/health", headers=admin)
    assert source_health.status_code == 200
    dependents = client.get("/api/v1/sources/datasets/hourly_ontario_market_demand/dependents", headers=admin)
    assert dependents.status_code == 200
    assert dependents.json()["dependent_products"]
    metric_health = client.get("/api/v1/metrics/ontario_electricity_demand/health", headers=admin)
    assert metric_health.status_code == 200
    freshness = client.get("/api/v1/governance/glossary/resolve", params={"q": "Expected Partial Period"}, headers=admin)
    assert freshness.status_code == 200
    assert freshness.json()["preferred_term"] == "Expected Partial Period"
    overview = client.get("/internal/v1/admin/overview", headers=admin)
    assert overview.status_code == 200
    assert "publisher_count" in overview.json()
    assert client.get("/internal/v1/admin/overview", headers={"X-API-Key": settings.dev_api_key_paid}).status_code == 403
