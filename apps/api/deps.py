from collections.abc import Generator

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from data_platform.db import get_session_factory
from data_platform.entitlement.identity import CallerIdentity, resolve_caller


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def require_admin(request: Request) -> CallerIdentity:
    """Restrict internal/admin APIs to Ask Bhalo administrators.

    Customer API keys must never unlock source, governance, or ingestion routes.
    """
    identity = resolve_caller(request)
    if identity.auth_method == "none":
        raise HTTPException(status_code=401, detail="Administrator authentication required.")
    if not identity.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return identity


def require_admin_docs(request: Request) -> CallerIdentity:
    """Gate Admin OpenAPI/Swagger.

    Customer API keys never receive the admin schema. Local development may allow
    unauthenticated reads when `admin_docs_require_auth` is false; production
    should set `ADMIN_DOCS_REQUIRE_AUTH=true`.
    """
    from data_platform.config import get_settings

    identity = resolve_caller(request)
    if identity.auth_method != "none" and not identity.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required.")
    if get_settings().admin_docs_require_auth:
        return require_admin(request)
    return identity


DbSession = Depends(get_db)
