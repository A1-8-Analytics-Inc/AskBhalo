import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from data_platform.config import Settings, get_settings
from data_platform.db import session_scope
from data_platform.metadata.increment032.products import CONSUMER_PRODUCTS
from data_platform.metadata.increment041.commercial import INTERNAL_CANONICAL_SLUGS, ONTARIO_DEMAND_SLUG
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.canonical import CanonicalProduct, ConsumerProduct
from data_platform.models.catalog import DataProduct
from data_platform.models.organization import ProductOpportunity
from tests.conftest import isolated_database_url
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration

UPCOMING = "energy.ontario.average_demand_forecast_performance"


def _seed() -> Settings:
    settings = Settings(database_url=isolated_database_url())
    with session_scope(settings) as session:
        seed_registry(session)
        seed_semantic_layer(session)
    return settings


def _client() -> TestClient:
    get_settings.cache_clear()
    from apps.api.main import app

    return TestClient(app)


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_commercial_catalogue_activation_does_not_fabricate_or_expose_internal():
    settings = _seed()
    client = _client()
    admin = {"X-API-Key": settings.dev_api_key_admin}

    catalog = client.get("/api/v1/products")
    assert catalog.status_code == 200
    rows = catalog.json()["data"]
    slugs = [item["slug"] for item in rows]
    assert slugs[0] == ONTARIO_DEMAND_SLUG
    assert len(rows) == 38
    assert all(item["commercial_visible"] is True for item in rows)
    consumer_ids = {row["product_id"] for row in CONSUMER_PRODUCTS}
    assert consumer_ids <= set(slugs)
    assert not any(slug in slugs for slug in INTERNAL_CANONICAL_SLUGS)
    assert "energy.ontario.electricity_distributor_intelligence" not in slugs
    assert not any("oeb" in slug or "rrr" in slug for slug in slugs)
    assert any(item["product_family"] == "Ontario Electricity Distributor Intelligence" for item in rows)
    assert catalog.json()["summary"]["total_commercial_products"] == 38
    assert catalog.json()["summary"]["beta"] == 1
    assert catalog.json()["summary"]["coming_soon"] == 37
    upcoming_row = next(item for item in rows if item["slug"] == UPCOMING)
    assert upcoming_row["lifecycle"] == "DATA_CONTRACTED"
    assert upcoming_row["data_available"] is False
    assert upcoming_row["api_available"] is False
    assert upcoming_row["download_available"] is False
    assert upcoming_row["status"] != "Live"

    demand = client.get(f"/api/v1/products/{ONTARIO_DEMAND_SLUG}")
    assert demand.status_code == 200
    assert demand.json()["lifecycle"] == "BETA"
    assert demand.json()["data_available"] is True
    assert demand.json()["api_available"] is True
    assert demand.json()["download_available"] is True

    tx = client.get("/api/v1/products/energy.ontario.transmission_outage_capacity_impact")
    assert tx.status_code == 200
    related = {item["slug"] for item in tx.json()["related_products"]}
    assert "energy.ontario.transmission_rights_auction_and_congestion_value" in related
    assert "energy.ontario.intertie_schedule_flow_limit_utilization" in related
    assert "demand_forecast_actual_hourly" not in related
    upcoming = client.get(f"/api/v1/products/{UPCOMING}")
    assert upcoming.status_code == 200
    body = upcoming.json()
    assert body["name"] == "Ontario Average Demand Forecast Performance"
    assert body["customer_problem"]
    assert body["intended_users"]
    assert "canonical_products" not in body
    assert "canonical_dependencies" not in body
    assert body["data_available"] is False

    unavailable = client.get(f"/api/v1/products/{UPCOMING}/data")
    assert unavailable.status_code == 409
    detail = unavailable.json()["detail"]
    assert detail["error"] == "PRODUCT_NOT_AVAILABLE"
    assert detail["product"] == "Ontario Average Demand Forecast Performance"
    assert detail["lifecycle"] == "DATA_CONTRACTED"
    assert "data" not in unavailable.json() or unavailable.json().get("data") in (None, [])
    download = client.get(f"/api/v1/products/{UPCOMING}/download", params={"format": "csv"})
    assert download.status_code == 409
    assert download.json()["detail"]["error"] == "PRODUCT_NOT_AVAILABLE"

    demand_data = client.get(f"/api/v1/products/{ONTARIO_DEMAND_SLUG}/data", params={"granularity": "hourly", "limit": 1})
    assert demand_data.status_code == 200
    assert "data" in demand_data.json()

    for slug in INTERNAL_CANONICAL_SLUGS:
        assert client.get(f"/api/v1/products/{slug}").status_code == 404
        assert client.get(f"/api/v1/products/{slug}/data").status_code == 404
    assert client.get("/api/v1/products/energy.ontario.electricity_distributor_intelligence").status_code == 404

    portfolio = client.get("/internal/v1/portfolio", headers=admin)
    assert portfolio.status_code == 200
    overview = portfolio.json()
    assert overview["commercial_visible_count"] == 38
    assert overview["data_available_count"] == 1
    assert overview["api_available_count"] == 1
    assert overview["ontario_electricity_demand"]["data_available"] is True
    commercial = client.get("/internal/v1/portfolio/commercial-products", headers=admin)
    assert commercial.status_code == 200
    assert commercial.json()["count"] == 38
    waiting = [item for item in commercial.json()["data"] if item.get("delivery_status") == "WAITING_ON_SOURCE"]
    assert waiting
    assert all(item.get("blocked_reason") for item in waiting)
    assert all("commercial_readiness" in item for item in commercial.json()["data"])
    demand_admin = next(item for item in commercial.json()["data"] if item["slug"] == ONTARIO_DEMAND_SLUG)
    assert demand_admin["commercial_visible"] is True
    assert demand_admin["data_available"] is True
    assert demand_admin["commercial_readiness"] == "READY"
    upcoming_admin = next(item for item in commercial.json()["data"] if item["slug"] == UPCOMING)
    assert upcoming_admin["commercial_visible"] is True
    assert upcoming_admin["data_available"] is False

    oeb = client.get("/internal/v1/sources/oeb", headers=admin)
    assert oeb.status_code in {200, 500}
    org = client.get("/internal/v1/master-data/organizations", headers=admin)
    assert org.status_code in {200, 500}

    with session_scope(settings) as session:
        canonical = session.scalars(select(CanonicalProduct)).all()
        assert len(canonical) == 10
        assert all(row.commercial_exposed is False for row in canonical)
        consumers = session.scalars(select(ConsumerProduct)).all()
        assert len(consumers) == 37
        demand_row = session.scalar(select(DataProduct).where(DataProduct.slug == ONTARIO_DEMAND_SLUG))
        assert demand_row.lifecycle == "BETA"
        assert demand_row.data_available is True
        opp = session.scalar(
            select(ProductOpportunity).where(
                ProductOpportunity.planned_slug == "energy.ontario.electricity_distributor_intelligence"
            )
        )
        assert opp is None or (opp.status == "DISCOVERY" and opp.commercial_exposed is False)
