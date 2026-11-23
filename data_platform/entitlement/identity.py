"""Caller identity for commercial entitlements.

The caller's plan is derived from a credential, never from a client-declared
tier header. A later billing system can replace the development key map with
Account → Subscription → Product Entitlement.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException, Request

from data_platform.config import Settings, get_settings

ANONYMOUS_PLAN = "FREE"
ROLE_CUSTOMER = "CUSTOMER"
ROLE_ADMIN = "ADMIN"


@dataclass(frozen=True)
class CallerIdentity:
    principal: str
    account_id: str | None
    plan: str
    auth_method: str
    role: str = ROLE_CUSTOMER

    @property
    def tier(self) -> str:
        return self.plan

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN


def extract_credential(request: Request | None) -> str | None:
    if request is None:
        return None
    header_key = request.headers.get("x-api-key")
    if header_key and header_key.strip():
        return header_key.strip()
    authorization = request.headers.get("authorization")
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token:
            return token
    return None


def resolve_caller(request: Request | None, settings: Settings | None = None) -> CallerIdentity:
    """Resolve the caller from API key or bearer token.

    Ignores X-Ask-Bhalo-Access-Tier and access_tier query parameters.
    """
    settings = settings or get_settings()
    credential = extract_credential(request)
    if not credential:
        return CallerIdentity(
            principal="anonymous",
            account_id=None,
            plan=ANONYMOUS_PLAN,
            auth_method="none",
            role=ROLE_CUSTOMER,
        )
    if credential == settings.dev_api_key_admin:
        return CallerIdentity("dev-admin", "acct_dev_admin", "PAID", "api_key", ROLE_ADMIN)
    if credential == settings.dev_api_key_paid:
        return CallerIdentity("dev-paid", "acct_dev_paid", "PAID", "api_key", ROLE_CUSTOMER)
    if credential == settings.dev_api_key_free:
        return CallerIdentity("dev-free", "acct_dev_free", "FREE", "api_key", ROLE_CUSTOMER)
    raise HTTPException(status_code=401, detail="Invalid API key.")
