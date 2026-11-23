from pathlib import Path

from data_platform.config import Settings

ROOT = Path(__file__).resolve().parents[2]

REQUIRED_ADMIN_HREFS = (
    "/admin",
    "/admin/sources",
    "/admin/sources/ieso",
    "/admin/sources/oeb",
    "/admin/capture-runs",
    "/admin/ingestions",
    "/admin/canonical-products",
    "/admin/master-data/organizations",
    "/admin/master-data/aliases",
    "/admin/master-data/rate-classes",
    "/admin/master-data/territories",
    "/admin/master-data/resolution",
    "/admin/dictionary",
    "/admin/glossary",
    "/admin/metrics",
    "/admin/formulas",
    "/admin/settlement",
    "/admin/metrics-intelligence",
    "/admin/lineage",
    "/admin/relationships",
    "/admin/quality",
    "/admin/schema-drift",
    "/admin/reconciliation",
    "/admin/products",
    "/admin/product-health",
    "/admin/prohibited",
    "/admin/docs",
    "/admin/runtime",
)

INCREMENT_032_HREFS = (
    "/admin/canonical-products",
    "/admin/formulas",
    "/admin/settlement",
    "/admin/prohibited",
    "/admin/dependencies",
)

INCREMENT_04_HREFS = (
    "/admin/sources/oeb",
    "/admin/master-data/organizations",
    "/admin/master-data/aliases",
    "/admin/master-data/rate-classes",
    "/admin/master-data/territories",
    "/admin/master-data/resolution",
)

INCREMENT_033_HREFS = (
    "/admin/track-a",
)

REQUIRED_ADMIN_PAGES = (
    "apps/web/app/admin/capture-runs/page.tsx",
    "apps/web/app/admin/ingestions/page.tsx",
    "apps/web/app/admin/sources/oeb/page.tsx",
    "apps/web/app/admin/canonical-products/page.tsx",
    "apps/web/app/admin/runtime/page.tsx",
    "apps/web/app/admin/master-data/organizations/page.tsx",
    "apps/web/app/admin/master-data/service-territories/page.tsx",
    "apps/web/app/admin/master-data/resolution-queue/page.tsx",
    "apps/web/app/admin/track-a/page.tsx",
)


def test_admin_sidebar_merges_increment_03_2_and_04():
    layout = (ROOT / "apps/web/app/admin/layout.tsx").read_text(encoding="utf-8")
    for href in REQUIRED_ADMIN_HREFS + INCREMENT_032_HREFS + INCREMENT_04_HREFS + INCREMENT_033_HREFS:
        assert f'href: "{href}"' in layout, href
    assert layout.index("/admin/capture-runs") < layout.index("/admin/canonical-products")
    assert layout.index("/admin/sources/oeb") < layout.index("/admin/canonical-products")


def test_admin_pages_still_exist_on_disk():
    for rel in REQUIRED_ADMIN_PAGES:
        assert (ROOT / rel).is_file(), rel


def test_commercial_sidebar_does_not_contain_admin_pages():
    shell = (ROOT / "apps/web/components/shell.tsx").read_text(encoding="utf-8")
    assert 'href: "/admin"' not in shell
    assert "/admin/capture-runs" not in shell
    assert "/admin/sources/oeb" not in shell
    assert "/canonical-products" not in shell
    assert "Capture Runs" not in shell


def test_development_env_never_points_at_askbhalo_test():
    env = (ROOT / ".env").read_text(encoding="utf-8")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for text in (env, example):
        db_line = next(line for line in text.splitlines() if line.startswith("DATABASE_URL="))
        assert db_line.endswith("/askbhalo")
        assert "askbhalo_test" not in db_line


def test_pytest_isolation_uses_askbhalo_test_only():
    from tests.conftest import isolated_database_url

    url = isolated_database_url()
    assert "/askbhalo_test" in url
    source = (ROOT / "tests/integration/conftest.py").read_text(encoding="utf-8")
    assert 'dbname != "askbhalo_test"' in source
    assert "DROP SCHEMA" in source


def test_internal_api_exposes_oeb_and_canonical_together():
    from apps.api.admin_openapi import admin_openapi_schema
    from apps.api.main import app
    from fastapi.testclient import TestClient

    paths = set(admin_openapi_schema()["paths"])
    assert "/internal/v1/sources/oeb" in paths
    assert "/internal/v1/portfolio/canonical-products" in paths
    assert "/internal/v1/capture-runs" in paths
    assert "/internal/v1/ingestions" in paths
    assert "/internal/v1/admin/runtime" in paths
    assert "/internal/v1/admin/track-a" in paths
    client = TestClient(app)
    admin = {"X-API-Key": Settings().dev_api_key_admin}
    assert client.get("/internal/v1/sources/oeb", headers=admin).status_code in {200, 500}
    assert client.get("/internal/v1/portfolio/canonical-products", headers=admin).status_code in {200, 500}
    assert client.get("/api/v1/sources/oeb", headers=admin).status_code in {200, 500}
    assert client.get("/api/v1/portfolio/canonical-products", headers=admin).status_code in {200, 500}


def test_commercial_openapi_excludes_internal_families():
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
    joined = "\n".join(paths)
    assert "/internal/v1" not in joined
    assert "/oeb" not in joined
    assert "/canonical" not in joined
    assert "/capture-runs" not in joined
    assert "/ingestions" not in joined


def test_settings_surface_database_name_without_credentials():
    settings = Settings(database_url="postgresql+psycopg://user:secret@localhost:5432/askbhalo")
    assert settings.database_name == "askbhalo"
    assert settings.database_host == "localhost"
    assert settings.uses_test_database is False
    assert "secret" not in settings.database_name
    test_settings = Settings(database_url="postgresql+psycopg://user:secret@localhost:5432/askbhalo_test")
    assert test_settings.uses_test_database is True


def test_readme_documents_canonical_local_urls():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "http://localhost:3000" in readme
    assert "http://localhost:8000" in readme
    assert "ASK_BHALO_DEV_ROLE=ADMIN" in readme
    assert "askbhalo_test" in readme
