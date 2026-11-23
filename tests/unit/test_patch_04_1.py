from pathlib import Path

from data_platform.metadata.increment032.contracts import CANONICAL_PRODUCTS
from data_platform.metadata.increment032.products import CONSUMER_PRODUCTS
from data_platform.metadata.increment041.commercial import (
    FAMILY_ORDER,
    INTERNAL_CANONICAL_SLUGS,
    ONTARIO_DEMAND_SLUG,
    catalogue_family_for_code,
)

ROOT = Path(__file__).resolve().parents[2]

EXPECTED_NAMES = [
    "Ontario Average Demand Forecast Performance",
    "Ontario Peak Demand Forecast Performance",
    "Demand Forecast Revision Tracker",
    "Adequacy Forecast vs Realized Demand Conditions",
    "FSA Small-Customer Load Intelligence",
    "Industrial Electricity Activity",
    "Dispatchable Generator Headroom",
    "Generator Utilization & Market Price",
    "Ontario Generation Mix & Demand Coverage",
    "Generator Contribution to Fuel Output",
    "Wind/Solar Facility Forecast Performance",
    "Provincial Variable Generation Forecast vs Demand",
    "SBG Export Relief Performance",
    "SBG Market Price Context",
    "DA–RT Ontario Zonal Price Convergence",
    "PD–RT Ontario Zonal Price Convergence",
    "Locational DA–RT LMP Convergence",
    "Locational Basis to Ontario Zonal Price",
    "Day-Ahead Constraint & LMP Dispersion",
    "Real-Time Constraint & Price Dispersion",
    "Global Market Power Condition Price Analysis",
    "Virtual Transaction Market Product",
    "LFDA & Price Deviation Context",
    "OR Shortfall Horizon Product",
    "Operating Reserve Activation & Price",
    "DA–PD–RT Operating Reserve Price Convergence",
    "Intertie Schedule, Flow & Limit Utilization",
    "Transmission Outage Capacity Impact",
    "Transmission Rights Auction & Congestion Value",
    "Transmission Peak & Network Charge Intelligence",
]


def test_registry_contains_all_thirty_commercially_visible_products():
    def _norm(name: str) -> str:
        return name.replace("–", "-").replace("—", "-")

    assert [_norm(row["name"]) for row in CONSUMER_PRODUCTS] == [_norm(name) for name in EXPECTED_NAMES]
    assert all(row["commercial_visible"] is True for row in CONSUMER_PRODUCTS)
    assert all(row["lifecycle"] != "LIVE" for row in CONSUMER_PRODUCTS)
    assert catalogue_family_for_code(1) == "Ontario Demand & Adequacy"
    assert catalogue_family_for_code(7) == "Generation & Renewables"
    assert catalogue_family_for_code(15) == "Market Prices & Congestion"
    assert catalogue_family_for_code(23) == "Operating Reserve"
    assert catalogue_family_for_code(27) == "Interties & Transmission"
    families = {row["catalogue_family"] for row in CONSUMER_PRODUCTS}
    assert families == set(FAMILY_ORDER) - {"Ontario Electricity Distributor Intelligence"}
    assert "Ontario Electricity Distributor Intelligence" in FAMILY_ORDER


def test_canonical_products_remain_internal_slugs():
    slugs = [row["slug"] for row in CANONICAL_PRODUCTS]
    assert slugs == list(INTERNAL_CANONICAL_SLUGS)
    assert ONTARIO_DEMAND_SLUG not in slugs
    assert [row["code"] for row in CANONICAL_PRODUCTS] == [f"C0{i}" for i in range(1, 10)]


def test_public_catalogue_groups_by_family_and_renders_upcoming_detail():
    catalogue = (ROOT / "apps/web/app/data-products/catalogue.tsx").read_text(encoding="utf-8")
    page = (ROOT / "apps/web/app/data-products/page.tsx").read_text(encoding="utf-8")
    combined = catalogue + "\n" + page
    for family in FAMILY_ORDER:
        assert family in combined
    assert "total_commercial_products" in catalogue
    assert "Data availability" in catalogue
    assert "API availability" in catalogue
    detail = (ROOT / "apps/web/app/data-products/[slug]/page.tsx").read_text(encoding="utf-8")
    assert "Coming Soon" in detail
    assert "What this product answers" in detail
    assert "Related products" in detail
    assert "customer_problem" in detail
    assert "intended_users" in detail
    assert "published_measures" in detail
    assert "ieso_equation_relationships" in detail
    assert "derived_measures" in detail
    assert "modelled_measures" in detail
    assert "data_available" in detail
    assert "Request Early Access" in detail
    assert "canonical_products" not in detail
    assert "prd_consumer" not in detail
    admin_portfolio = (ROOT / "apps/web/app/admin/portfolio/page.tsx").read_text(encoding="utf-8")
    assert "commercial_visible" in admin_portfolio
    assert "canonical_dependencies" in admin_portfolio
    assert "blocked_reason" in admin_portfolio
    assert "published_count" in admin_portfolio
    assert "commercial_readiness" in admin_portfolio


def test_commercial_openapi_still_excludes_internal_source_and_canonical_apis():
    from apps.api.main import app

    schema = app.openapi()
    paths = schema["paths"]
    joined = "\n".join(paths)
    assert set(paths) == {
        "/health",
        "/ready",
        "/api/v1/products",
        "/api/v1/products/{slug}",
        "/api/v1/products/{slug}/data",
        "/api/v1/products/{slug}/download",
    }
    assert "/internal/v1" not in joined
    assert "/canonical" not in joined
    assert "/oeb" not in joined
    assert "demand_forecast_actual_hourly" not in joined
    assert "/api/v1/sources" not in joined
