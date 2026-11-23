from pathlib import Path

from fastapi.testclient import TestClient

from data_platform.config import Settings

ROOT = Path(__file__).resolve().parents[2]

REQUIRED_ADMIN_PATHS = (
    "/internal/v1/sources",
    "/internal/v1/sources/ieso",
    "/internal/v1/sources/ieso/datasets",
    "/internal/v1/sources/ieso/datasets/{slug}",
    "/internal/v1/sources/ieso/datasets/{slug}/health",
    "/internal/v1/publishers",
    "/internal/v1/ingestions",
    "/internal/v1/capture-runs",
    "/internal/v1/governance/glossary",
    "/internal/v1/governance/dictionary",
    "/internal/v1/governance/quality",
    "/internal/v1/metrics",
    "/internal/v1/metrics/{metric_slug}",
    "/internal/v1/metrics/{metric_slug}/lineage",
    "/internal/v1/graph/neighborhood",
    "/internal/v1/quality",
    "/internal/v1/reconciliation",
    "/internal/v1/schema-drift",
    "/internal/v1/product-families",
    "/internal/v1/data-products",
    "/internal/v1/data-products/{slug}/health",
    "/internal/v1/data-products/{slug}/lineage",
    "/internal/v1/data-products/{slug}/quality",
    "/internal/v1/energy/ontario/demand/hourly",
    "/internal/v1/admin/overview",
    "/internal/v1/admin/runtime",
    "/internal/v1/sources/oeb",
    "/internal/v1/sources/oeb/datasets",
    "/internal/v1/publishers/{slug}",
    "/internal/v1/master-data/organizations",
    "/internal/v1/master-data/resolution-queue",
    "/internal/v1/master-data/rate-classes",
    "/internal/v1/portfolio",
    "/internal/v1/portfolio/canonical-products",
    "/internal/v1/portfolio/consumer-products",
    "/internal/v1/portfolio/commercial-products",
    "/internal/v1/portfolio/formulas",
    "/internal/v1/portfolio/settlement-equations",
    "/internal/v1/portfolio/prohibited-calculations",
    "/internal/v1/portfolio/backlog",
)


def _operation_count(schema: dict) -> int:
    count = 0
    for methods in schema["paths"].values():
        count += sum(1 for name in methods if name.lower() in {"get", "post", "put", "patch", "delete"})
    return count


def test_commercial_openapi_stays_small_and_excludes_admin_docs():
    from apps.api.main import app

    schema = app.openapi()
    paths = schema["paths"]
    assert set(paths) == {
        "/health",
        "/ready",
        "/api/v1/products",
        "/api/v1/products/{slug}",
        "/api/v1/products/{slug}/data",
        "/api/v1/products/{slug}/download",
    }
    assert _operation_count(schema) == 6
    joined = "\n".join(paths)
    assert "/admin/docs" not in joined
    assert "/internal/v1" not in joined
    assert "/api/v1/sources" not in joined
    assert "/api/v1/data-products" not in joined
    assert "/oeb" not in joined
    assert "rrr" not in joined.lower()


def test_admin_openapi_documents_internal_inventory():
    from apps.api.admin_openapi import admin_openapi_schema

    schema = admin_openapi_schema()
    assert schema["info"]["title"] == "Ask Bhalo Admin API"
    assert "Not part of the commercial customer API contract" in schema["info"]["description"]
    paths = schema["paths"]
    joined = "\n".join(paths)
    for path in REQUIRED_ADMIN_PATHS:
        assert path in paths, path
    assert "/api/v1/products" not in paths
    assert "/api/v1/sources" not in paths
    assert "/api/v1/products/oeb" not in joined
    assert "/products/oeb" not in joined
    assert "/internal/v1/data-products/{slug}/data" in paths
    assert _operation_count(schema) >= 40
    tags = {tag["name"] for tag in schema.get("tags", [])}
    assert "Source Catalog" in tags
    assert "Business Glossary" in tags
    assert "Knowledge Graph" in tags


def test_admin_docs_reject_customer_keys_and_serve_schema():
    from apps.api.main import app

    client = TestClient(app)
    paid = {"X-API-Key": Settings().dev_api_key_paid}
    admin = {"X-API-Key": Settings().dev_api_key_admin}
    assert client.get("/admin/openapi.json", headers=paid).status_code == 403
    assert client.get("/admin/docs", headers=paid).status_code == 403
    anonymous = client.get("/admin/openapi.json")
    assert anonymous.status_code == 200
    body = client.get("/admin/openapi.json", headers=admin)
    assert body.status_code == 200
    assert body.json()["info"]["title"] == "Ask Bhalo Admin API"
    docs = client.get("/admin/docs", headers=admin)
    assert docs.status_code == 200
    assert "Ask Bhalo Admin API" in docs.text
    assert "Not part of the commercial customer API contract" in docs.text
    assert client.get("/internal/v1/sources/ieso").status_code == 401
    assert client.get("/internal/v1/sources/ieso", headers=paid).status_code == 403


def test_api_explorer_is_admin_only_in_the_ui():
    admin_layout = (ROOT / "apps/web/app/admin/layout.tsx").read_text(encoding="utf-8")
    developers = (ROOT / "apps/web/app/developers/page.tsx").read_text(encoding="utf-8")
    assert 'href: "/admin/docs"' in admin_layout
    assert "API Explorer" in admin_layout
    assert "/admin/docs" not in developers
    assert "API Explorer" not in developers
    assert (ROOT / "apps/web/app/admin/docs/page.tsx").exists()
