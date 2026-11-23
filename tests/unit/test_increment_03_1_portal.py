from pathlib import Path

import pytest
from fastapi import HTTPException
from starlette.datastructures import Headers

from data_platform.config import Settings
from data_platform.entitlement.engine import evaluate_history_window, history_years_for_tier, resolve_access_tier
from data_platform.entitlement.identity import resolve_caller

ROOT = Path(__file__).resolve().parents[2]
CUSTOMER_PAGES = [
    ROOT / "apps/web/app/developers/page.tsx",
    ROOT / "apps/web/app/developers/docs/page.tsx",
    ROOT / "apps/web/app/developers/keys/page.tsx",
    ROOT / "apps/web/app/developers/usage/page.tsx",
    ROOT / "apps/web/app/docs/page.tsx",
    ROOT / "apps/web/app/page.tsx",
    ROOT / "apps/web/app/terms/page.tsx",
    ROOT / "apps/web/app/privacy/page.tsx",
    ROOT / "apps/web/app/account/page.tsx",
    ROOT / "apps/web/components/shell.tsx",
]
FORBIDDEN_API_PATHS = (
    "/assets/day-ahead-forecast",
    "/assets/pre-dispatch-forecast",
    "/assets/realtime-system-demand",
    "day-ahead-forecast/data",
    "pre-dispatch-forecast/data",
    "realtime-system-demand/data",
    "/schema",
    "/provenance",
    "/metrics/",
    "/analytics/",
    "/graph/",
    "/lineage/",
    "/quality/",
    "/reconciliation/",
    "view=forecast",
    "/api/v1/data-products/",
    "/api/v1/sources/",
    "/api/v1/governance/",
)
INCREMENT_MARKERS = ("Increment 01", "Increment 02", "Increment 03", "Build Increment")


class _Request:
    def __init__(self, headers: dict[str, str] | None = None):
        self.headers = Headers(headers or {})


def test_history_windows_are_one_and_five_years():
    assert history_years_for_tier("FREE") == 1
    assert history_years_for_tier("PAID") == 5


def test_anonymous_caller_is_free_even_with_spoofed_tier_header():
    settings = Settings()
    identity = resolve_caller(_Request({"X-Ask-Bhalo-Access-Tier": "PAID"}), settings)
    assert identity.plan == "FREE"
    assert identity.principal == "anonymous"


def test_admin_api_key_assigns_admin_role():
    settings = Settings()
    identity = resolve_caller(_Request({"X-API-Key": settings.dev_api_key_admin}), settings)
    assert identity.role == "ADMIN"
    assert identity.is_admin is True
    customer = resolve_caller(_Request({"X-API-Key": settings.dev_api_key_paid}), settings)
    assert customer.role == "CUSTOMER"
    assert customer.is_admin is False


def test_paid_api_key_and_bearer_token_assign_paid_plan():
    settings = Settings()
    by_key = resolve_caller(_Request({"X-API-Key": settings.dev_api_key_paid}), settings)
    by_bearer = resolve_caller(
        _Request({"Authorization": f"Bearer {settings.dev_api_key_paid}"}),
        settings,
    )
    assert by_key.plan == "PAID"
    assert by_bearer.plan == "PAID"


def test_unknown_api_key_is_rejected():
    with pytest.raises(HTTPException) as exc:
        resolve_caller(_Request({"X-API-Key": "not-a-real-key"}), Settings())
    assert exc.value.status_code == 401


def test_resolve_access_tier_ignores_explicit_client_value():
    request = _Request({"X-Ask-Bhalo-Access-Tier": "PAID", "access_tier": "PAID"})
    assert resolve_access_tier(request, explicit="PAID") == "FREE"


def test_free_window_rejects_history_beyond_one_year():
    from datetime import date

    decision = evaluate_history_window(
        product_slug="energy.ontario.electricity_demand",
        tier="FREE",
        available_start=date(2002, 1, 1),
        available_end=date(2026, 8, 25),
        requested_start=date(2024, 1, 1),
        requested_end=date(2026, 8, 25),
        as_of=date(2026, 8, 25),
    )
    assert decision.permitted is False
    assert decision.entitled_history_start == date(2025, 8, 25)


def test_paid_window_rejects_history_beyond_five_years():
    from datetime import date

    decision = evaluate_history_window(
        product_slug="energy.ontario.electricity_demand",
        tier="PAID",
        available_start=date(2002, 1, 1),
        available_end=date(2026, 8, 25),
        requested_start=date(2018, 1, 1),
        requested_end=date(2026, 8, 25),
        as_of=date(2026, 8, 25),
    )
    assert decision.permitted is False
    assert decision.entitled_history_start == date(2021, 8, 26)


def test_developer_portal_does_not_list_internal_assets_or_increments():
    combined = "\n".join(path.read_text(encoding="utf-8") for path in CUSTOMER_PAGES)
    for marker in INCREMENT_MARKERS:
        assert marker not in combined
    for fragment in FORBIDDEN_API_PATHS:
        assert fragment not in combined
    assert "X-Ask-Bhalo-Access-Tier" not in combined
    assert "/api/v1/products/energy.ontario.electricity_demand/data" in combined
    assert "FREE" not in combined or "Historical access available to your account" in combined
    developers = (ROOT / "apps/web/app/developers/page.tsx").read_text(encoding="utf-8")
    assert "Free" not in developers
    assert "Paid" not in developers
    assert "1 year" not in developers
    assert "5 years" not in developers
    assert "/schema" not in developers
    assert "/provenance" not in developers
    assert "/metrics" not in developers
    assert "demand-trends" not in developers
    assert "Coming Soon" not in developers
    assert "Day-Ahead" not in developers
    assert "Pre-dispatch" not in developers
    assert "/admin" not in developers
    assert "/internal" not in developers
    assert "/api/v1/products/oeb" not in developers
    assert "RRR" not in developers


def test_customer_nav_excludes_operator_surfaces():
    shell = (ROOT / "apps/web/components/shell.tsx").read_text(encoding="utf-8")
    for label in ("Data Products", "Explore", "Developers", "Documentation", "Account"):
        assert label in shell
    assert '{ href: "/sources"' not in shell
    assert '{ href: "/metrics"' not in shell
    assert '{ href: "/governance"' not in shell
    assert (ROOT / "apps/web/app/admin/page.tsx").exists()
    assert (ROOT / "apps/web/middleware.ts").exists()


def test_footer_is_commercial_and_has_no_implementation_language():
    footer = (ROOT / "apps/web/components/shell.tsx").read_text(encoding="utf-8")
    assert "Ask Bhalo — governed public data products for Canada." in footer
    assert "Increment" not in footer
    assert "IESO catalog" not in footer
    assert "Build Increment" not in footer


def test_openapi_exposes_commercial_routes_not_source_assets():
    from apps.api.main import app

    schema = app.openapi()
    paths = schema["paths"]
    joined = "\n".join(paths)
    assert "/api/v1/products" in paths
    assert "/api/v1/products/{slug}" in paths
    assert "/api/v1/products/{slug}/data" in paths
    assert "/api/v1/products/{slug}/download" in paths
    assert "/api/v1/products/{slug}/schema" not in paths
    assert "/api/v1/products/{slug}/metrics" not in paths
    assert "/api/v1/products/{slug}/provenance" not in paths
    assert "/api/v1/products/{slug}/analytics/demand-trends" not in paths
    assert "/api/v1/data-products" not in joined
    assert "day-ahead-forecast" not in joined
    assert "pre-dispatch-forecast" not in joined
    assert "realtime-system-demand" not in joined
    assert "forecast-performance" not in joined
    assert "view=forecast" not in joined
    assert "/schema" not in joined
    assert "/provenance" not in joined
    assert "/metrics" not in joined
    assert "/analytics" not in joined
    assert "/api/v1/sources" not in joined
    assert "/internal/v1" not in joined
    assert "/energy/ontario/demand" not in joined
    description = schema.get("info", {}).get("description", "")
    assert "X-Ask-Bhalo-Access-Tier" not in description
    assert "X-API-Key" in description or "Bearer" in description
