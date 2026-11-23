"""Separate OpenAPI/Swagger surface for Ask Bhalo administrators.

Commercial `/docs` stays small. This module documents `/internal/v1` routes only.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import HTMLResponse, JSONResponse

from apps.api.deps import require_admin_docs
from apps.api.routes.catalog import router as catalog_router
from apps.api.routes.demand import router as demand_router
from apps.api.routes.graph import router as graph_router
from apps.api.routes.governance import router as governance_router
from apps.api.routes.health import router as health_router
from apps.api.routes.master_data import router as master_data_router
from apps.api.routes.metrics import router as metrics_router
from apps.api.routes.ops import router as ops_router
from apps.api.routes.portfolio import router as portfolio_router
from apps.api.routes.products import family_router, router as products_router
from apps.api.routes.registry import router as registry_router
from data_platform.config import get_settings

ADMIN_DESCRIPTION = """
Internal platform operations, governance and data-product management APIs.

**Internal Ask Bhalo interface. Not part of the commercial customer API contract.**

Authenticate Try-it-out calls with an administrator `X-API-Key`. Customer API keys are rejected.
"""

ADMIN_TAGS = [
    {"name": "Platform", "description": "Service health and operator overview."},
    {"name": "Publishers", "description": "Source organizations and geographies."},
    {"name": "Source Catalog", "description": "Datasets, categories, discovery and catalog changes."},
    {"name": "Capture & Ingestion", "description": "Capture runs, source ingestions and raw artifact metadata."},
    {"name": "Data Dictionary", "description": "Physical source fields and canonical data elements."},
    {"name": "Business Glossary", "description": "Governed terms, aliases and semantic relationships."},
    {"name": "Metrics Governance", "description": "Metric registry, certification and metric health."},
    {"name": "Metrics Intelligence Matrix", "description": "Source-to-metric relationships, product use, quality and freshness."},
    {"name": "Data Products", "description": "Product registry, assets, maturity, coverage, health and dependencies."},
    {"name": "Lineage", "description": "Upstream and downstream lineage."},
    {"name": "Knowledge Graph", "description": "Entities, edges, neighborhoods and relationship types."},
    {"name": "Data Quality", "description": "Rules, results, missing observations and record fates."},
    {"name": "Reconciliation", "description": "Discovered, parsed, standardized, rejected and published counts."},
    {"name": "Schema Drift", "description": "Schema fingerprints, drift events and review status."},
    {"name": "IESO Operations", "description": "Demand pipeline and ephemeral forecast capture."},
    {"name": "Master Data", "description": "Organizations, aliases, rate classes, service territories and resolution."},
    {"name": "IESO Product Portfolio", "description": "Canonical contracts, consumer products, formulas, settlement and backlog."},
]

router = APIRouter(include_in_schema=False)


def build_admin_schema_app() -> FastAPI:
    """A documentation-only app. Routes are not served from this instance."""
    schema_app = FastAPI(
        title="Ask Bhalo Admin API",
        description=ADMIN_DESCRIPTION,
        version=get_settings().pipeline_version,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        openapi_tags=ADMIN_TAGS,
    )
    schema_app.include_router(health_router)
    for item in (
        products_router,
        family_router,
        demand_router,
        registry_router,
        catalog_router,
        metrics_router,
        graph_router,
        governance_router,
        ops_router,
        master_data_router,
        portfolio_router,
    ):
        schema_app.include_router(item, prefix="/internal/v1")
    return schema_app


_SCHEMA_APP: FastAPI | None = None


def get_schema_app() -> FastAPI:
    global _SCHEMA_APP
    if _SCHEMA_APP is None:
        _SCHEMA_APP = build_admin_schema_app()
    return _SCHEMA_APP


def admin_openapi_schema() -> dict:
    schema = get_openapi(
        title="Ask Bhalo Admin API",
        version=get_settings().pipeline_version,
        description=ADMIN_DESCRIPTION,
        routes=get_schema_app().routes,
        tags=ADMIN_TAGS,
    )
    schema["info"]["x-audience"] = "admin"
    components = schema.setdefault("components", {})
    components["securitySchemes"] = {
        "AdminApiKey": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
            "description": "Ask Bhalo administrator credential. Customer API keys are rejected.",
        }
    }
    schema["security"] = [{"AdminApiKey": []}]
    return schema


@router.get("/admin/openapi.json", include_in_schema=False)
def admin_openapi(_: object = Depends(require_admin_docs)) -> JSONResponse:
    return JSONResponse(admin_openapi_schema())


@router.get("/admin/docs", include_in_schema=False)
def admin_docs(request: Request, _: object = Depends(require_admin_docs)) -> HTMLResponse:
    html = get_swagger_ui_html(
        openapi_url="/admin/openapi.json",
        title="Ask Bhalo Admin API",
        swagger_ui_parameters={
            "persistAuthorization": True,
            "defaultModelsExpandDepth": -1,
            "docExpansion": "list",
        },
    )
    banner = """
<style>
  .askbhalo-admin-banner {
    background: #3f1d1d;
    color: #f7e7e7;
    padding: 16px 24px;
    font-family: Georgia, serif;
    border-bottom: 4px solid #b42318;
  }
  .askbhalo-admin-banner h1 { margin: 0; font-size: 28px; font-weight: 600; }
  .askbhalo-admin-banner p { margin: 6px 0 0; font-size: 15px; opacity: 0.92; }
  .askbhalo-admin-banner .warn {
    margin-top: 10px;
    display: inline-block;
    background: #b42318;
    color: #fff;
    font-family: ui-sans-serif, system-ui, sans-serif;
    font-size: 12px;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    padding: 6px 10px;
  }
</style>
<div class="askbhalo-admin-banner">
  <h1>Ask Bhalo Admin API</h1>
  <p>Internal platform operations, governance and data-product management APIs.</p>
  <div class="warn">Internal Ask Bhalo interface. Not part of the commercial customer API contract.</div>
</div>
"""
    body = html.body.decode("utf-8").replace("<body>", "<body>" + banner, 1)
    return HTMLResponse(body)
