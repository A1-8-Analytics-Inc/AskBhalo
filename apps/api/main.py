from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.admin_openapi import router as admin_docs_router
from apps.api.deps import require_admin
from apps.api.routes.catalog import router as catalog_router
from apps.api.routes.commercial import register_commercial_routes
from apps.api.routes.demand import router as demand_router
from apps.api.routes.graph import router as graph_router
from apps.api.routes.governance import router as governance_router
from apps.api.routes.health import router as health_router
from apps.api.routes.master_data import router as master_data_router
from apps.api.routes.metrics import router as metrics_router
from apps.api.routes.ops import router as ops_router
from apps.api.routes.portfolio import router as portfolio_router
from apps.api.routes.products import family_router, router as products_router
from apps.api.routes.public import router as public_products_router
from apps.api.routes.registry import router as registry_router
from data_platform.config import get_settings
from data_platform.logging import configure_logging

settings = get_settings()
configure_logging(settings)

app = FastAPI(
    title="Ask Bhalo API",
    description=(
        "Commercial API for Ask Bhalo data products. External developers consume "
        "finished governed products. Identify with `X-API-Key` or "
        "`Authorization: Bearer`. Historical access is determined by your account."
    ),
    version=settings.pipeline_version,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=[
        {"name": "products", "description": "Ask Bhalo commercial data products"},
        {"name": "health", "description": "Operational liveness and readiness"},
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_commercial_routes(products_router)
app.include_router(health_router)
app.include_router(public_products_router)
app.include_router(admin_docs_router)

INTERNAL_ROUTERS = (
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
)
for router in INTERNAL_ROUTERS:
    app.include_router(
        router,
        prefix="/api/v1",
        include_in_schema=False,
        dependencies=[Depends(require_admin)],
    )
    app.include_router(
        router,
        prefix="/internal/v1",
        include_in_schema=False,
        dependencies=[Depends(require_admin)],
    )
