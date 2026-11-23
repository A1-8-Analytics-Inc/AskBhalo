"""Public commercial catalogue: released demand + IESO analytical products + OEB Wave 1 SKUs."""

from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.metadata.increment041.commercial import (
    CUSTOMER_USES,
    DISTRIBUTOR_INTELLIGENCE_SLUG,
    FAMILY_ORDER,
    INTERNAL_CANONICAL_SLUGS,
    ONTARIO_DEMAND_COPY,
    ONTARIO_DEMAND_SLUG,
    commercial_readiness,
    methodology_note,
    related_codes_for,
    split_csv,
    status_badge,
)
from data_platform.commercial.oeb import ZERO_NOTE
from data_platform.commercial.track_a import _TRACK_A_METHODOLOGY
from data_platform.models.canonical import CanonicalProduct, ConsumerProduct
from data_platform.models.catalog import DataProduct

ATTRIBUTION = (
    "Built from authoritative public energy data and transformed, validated and governed by Ask Bhalo."
)
GRANULARITIES = ("hourly", "daily", "monthly", "annual")
FAMILY_RANK = {name: index for index, name in enumerate(FAMILY_ORDER)}


def _oeb_methodology(row) -> str:
    return (
        "Published [P] measures are OEB RRR values at native annual grain. "
        "Ask Bhalo [D] measures are deterministic (growth, mix, CAIDI = SAIDI/SAIFI, peer statistics). "
        f"{ZERO_NOTE} "
        "OEB distributor demand is not IESO Ontario Demand. Customers are not connections. "
        "No weighted utility score is published."
    )


@dataclass
class CommercialProduct:
    slug: str
    name: str
    description: str
    lifecycle: str
    commercial_visible: bool
    data_available: bool
    api_available: bool
    download_available: bool
    catalogue_family: str
    grain: str
    customer_problem: str
    intended_users: str
    published_measures: list[str]
    ieso_equation_relationships: list[str]
    derived_measures: list[str]
    modelled_measures: list[str]
    known_limitations: str
    kind: str
    product_code: int | None = None
    delivery_status: str = "ON_TRACK"
    commercial_priority: int | None = None
    canonical_dependencies: str | None = None
    missing_source_dependencies: str | None = None
    blocked_reason: str | None = None
    source_dependencies: str | None = None
    history_note: str | None = None
    freshness: str | None = None
    product_available_start: str | None = None
    product_available_end: str | None = None
    methodology: str = ""
    last_updated: str | None = None
    customer_uses: tuple[str, ...] = ()
    sort_key: tuple = field(default_factory=tuple)

    @property
    def status_badge(self) -> str:
        return status_badge(self.lifecycle, self.data_available)


def _demand_item(row: DataProduct) -> CommercialProduct:
    copy = ONTARIO_DEMAND_COPY
    return CommercialProduct(
        slug=row.slug,
        name=row.name,
        description=copy["description"],
        lifecycle=getattr(row, "lifecycle", None) or "BETA",
        commercial_visible=bool(getattr(row, "commercial_visible", True)),
        data_available=bool(getattr(row, "data_available", True)),
        api_available=bool(getattr(row, "api_available", True)),
        download_available=bool(getattr(row, "download_available", True)),
        catalogue_family=getattr(row, "catalogue_family", None) or copy["catalogue_family"],
        grain=copy["grain"],
        customer_problem=getattr(row, "customer_problem", None) or copy["customer_problem"],
        intended_users=getattr(row, "intended_users", None) or copy["intended_users"],
        published_measures=list(copy["published_measures"]),
        ieso_equation_relationships=list(copy["ieso_equation_relationships"]),
        derived_measures=list(copy["derived_measures"]),
        modelled_measures=list(copy["modelled_measures"]),
        known_limitations=copy["known_limitations"],
        kind="released",
        product_code=0,
        delivery_status=getattr(row, "delivery_status", None) or "READY",
        commercial_priority=0,
        canonical_dependencies="Released curated Ontario Electricity Demand (not C01–C09)",
        missing_source_dependencies=None,
        blocked_reason=None,
        source_dependencies="IESO Hourly Ontario and Market Demand",
        history_note="Hourly history from the published Ontario and market demand series, limited by your account’s history window.",
        freshness=getattr(row, "freshness_target", None),
        methodology="Governed hourly Ontario Demand and Market Demand published as a reusable Ask Bhalo product.",
        last_updated=row.updated_at.isoformat() if getattr(row, "updated_at", None) else None,
        customer_uses=CUSTOMER_USES["Ontario Demand & Adequacy"],
        sort_key=(-1, 0, 0),
    )


def _consumer_item(row: ConsumerProduct) -> CommercialProduct:
    delivery = getattr(row, "delivery_status", None) or (
        "WAITING_ON_SOURCE" if row.status == "BLOCKED" else "ON_TRACK"
    )
    missing = row.missing_sources
    family = getattr(row, "catalogue_family", None) or "Ontario Demand & Adequacy"
    coverage = (row.existing_coverage or "").split("/", 1)
    available_start = coverage[0] or None if coverage and coverage[0] else None
    available_end = coverage[1] if len(coverage) == 2 and coverage[1] else None
    return CommercialProduct(
        slug=row.product_id,
        name=row.name,
        description=row.description,
        lifecycle=getattr(row, "lifecycle", None) or "DATA_CONTRACTED",
        commercial_visible=bool(getattr(row, "commercial_visible", False)),
        data_available=bool(getattr(row, "data_available", False)),
        api_available=bool(getattr(row, "api_available", False)),
        download_available=bool(getattr(row, "download_available", False)),
        catalogue_family=family,
        grain=row.grain,
        customer_problem=getattr(row, "customer_problem", None) or row.description,
        intended_users=getattr(row, "intended_users", None) or "",
        published_measures=split_csv(row.published_metrics),
        ieso_equation_relationships=split_csv(row.ieso_equations),
        derived_measures=split_csv(row.derived_metrics),
        modelled_measures=[],
        known_limitations=row.known_limitations,
        kind="consumer",
        product_code=row.product_code,
        delivery_status=delivery,
        commercial_priority=row.commercial_priority,
        canonical_dependencies=row.canonical_products,
        missing_source_dependencies=missing,
        blocked_reason=missing if delivery in {"BLOCKED", "WAITING_ON_SOURCE"} else None,
        source_dependencies=row.source_families,
        history_note=(
            "Historical coverage will be published with the first data release."
            if not row.data_available
            else (row.history or "Historical coverage is published with the product.")
        ),
        freshness=row.freshness,
        product_available_start=available_start,
        product_available_end=available_end,
        methodology=_oeb_methodology(row) if int(row.product_code or 0) >= 31 else (
            _TRACK_A_METHODOLOGY.get(row.product_code) or methodology_note(row.commercial_reproducibility)
        ),
        last_updated=None,
        customer_uses=CUSTOMER_USES.get(family, ()),
        sort_key=(
            FAMILY_RANK.get(family, 99),
            row.product_code,
            0,
        ),
    )


def list_commercial_products(db: Session) -> list[CommercialProduct]:
    items: list[CommercialProduct] = []
    for row in db.scalars(select(DataProduct).order_by(DataProduct.slug)).all():
        if row.slug in INTERNAL_CANONICAL_SLUGS:
            continue
        if row.slug == DISTRIBUTOR_INTELLIGENCE_SLUG:
            continue
        if not bool(getattr(row, "commercial_visible", False)) and row.slug != ONTARIO_DEMAND_SLUG:
            continue
        if row.slug == ONTARIO_DEMAND_SLUG or bool(getattr(row, "commercial_visible", False)):
            items.append(_demand_item(row))
    for row in db.scalars(select(ConsumerProduct).order_by(ConsumerProduct.product_code)).all():
        if not bool(getattr(row, "commercial_visible", False)):
            continue
        items.append(_consumer_item(row))
    items.sort(key=lambda item: item.sort_key)
    return items


def get_commercial_product(db: Session, slug: str) -> CommercialProduct | None:
    if slug in INTERNAL_CANONICAL_SLUGS or slug == DISTRIBUTOR_INTELLIGENCE_SLUG:
        return None
    canonical = db.scalar(select(CanonicalProduct).where(CanonicalProduct.slug == slug))
    if canonical is not None:
        return None
    demand = db.scalar(select(DataProduct).where(DataProduct.slug == slug))
    if demand is not None:
        item = _demand_item(demand)
        return item if item.commercial_visible or slug == ONTARIO_DEMAND_SLUG else None
    consumer = db.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == slug))
    if consumer is None:
        return None
    item = _consumer_item(consumer)
    return item if item.commercial_visible else None


def require_commercial_product(db: Session, slug: str) -> CommercialProduct:
    item = get_commercial_product(db, slug)
    if item is None:
        raise HTTPException(status_code=404, detail="Data product not found")
    return item


def unavailable_error(item: CommercialProduct, capability: str) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "error": "PRODUCT_NOT_AVAILABLE",
            "product": item.name,
            "slug": item.slug,
            "name": item.name,
            "lifecycle": item.lifecycle,
            "status": item.status_badge,
            "capability": capability,
            "commercial_visible": item.commercial_visible,
            "data_available": item.data_available,
            "api_available": item.api_available,
            "download_available": item.download_available,
            "message": (
                f"{item.name} is listed in the Ask Bhalo catalogue, but {capability} is not available yet."
            ),
        },
    )


def public_list_item(item: CommercialProduct) -> dict:
    payload = {
        "id": item.slug,
        "slug": item.slug,
        "name": item.name,
        "description": item.description,
        "value_proposition": item.description,
        "lifecycle": item.lifecycle,
        "status": item.status_badge,
        "status_badge": item.status_badge,
        "commercial_visible": item.commercial_visible,
        "data_available": item.data_available,
        "api_available": item.api_available,
        "download_available": item.download_available,
        "product_family": item.catalogue_family,
        "history_availability": item.history_note,
        "freshness": item.freshness,
        "product_available_start": item.product_available_start,
        "product_available_end": item.product_available_end,
        "last_updated": item.last_updated,
        "customer_uses": list(item.customer_uses),
        "attribution": ATTRIBUTION,
    }
    if item.data_available:
        payload["granularities"] = list(GRANULARITIES)
        payload["formats"] = ["json", "csv", "parquet"]
    else:
        payload["granularities"] = []
        payload["formats"] = []
    return payload


def _related_payload(item: CommercialProduct, catalog: list[CommercialProduct]) -> list[dict]:
    if item.kind == "released":
        codes = [1, 2, 4]
    elif item.product_code:
        codes = related_codes_for(item.product_code)
    else:
        codes = []
    by_code = {row.product_code: row for row in catalog if row.product_code}
    related = []
    for code in codes:
        other = by_code.get(code)
        if other is None:
            continue
        related.append(
            {
                "slug": other.slug,
                "name": other.name,
                "status": other.status_badge,
                "product_family": other.catalogue_family,
            }
        )
    return related


def public_detail(item: CommercialProduct, catalog: list[CommercialProduct] | None = None) -> dict:
    catalog = catalog if catalog is not None else [item]
    payload = public_list_item(item)
    payload.update(
        {
            "customer_problem": item.customer_problem,
            "intended_users": item.intended_users,
            "expected_grain": item.grain,
            "grain": item.grain,
            "published_measures": item.published_measures,
            "ieso_equation_relationships": item.ieso_equation_relationships,
            "derived_measures": item.derived_measures,
            "modelled_measures": item.modelled_measures,
            "known_limitations": item.known_limitations,
            "methodology": item.methodology,
            "related_products": _related_payload(item, catalog),
            "build_status": {
                "defined": True,
                "being_built": item.lifecycle in {"DATA_CONTRACTED", "DATA_BUILDING", "VALIDATING"},
                "blocked": item.delivery_status in {"BLOCKED", "WAITING_ON_SOURCE"},
                "customers_will_receive": (
                    "Governed historical series, API, and downloads."
                    if item.data_available
                    else "A governed historical series with API and download access when the pipeline is live."
                ),
            },
            "kind": item.kind,
        }
    )
    return payload


def catalogue_summary(items: list[CommercialProduct]) -> dict:
    return {
        "total_commercial_products": len(items),
        "live": sum(1 for item in items if item.lifecycle == "LIVE"),
        "beta": sum(1 for item in items if item.lifecycle == "BETA"),
        "validating": sum(1 for item in items if item.lifecycle == "VALIDATING"),
        "in_development": sum(1 for item in items if item.lifecycle == "DATA_BUILDING"),
        "coming_soon": sum(1 for item in items if not item.data_available),
        "data_available": sum(1 for item in items if item.data_available),
        "api_available": sum(1 for item in items if item.api_available),
        "download_available": sum(1 for item in items if item.download_available),
    }


def admin_commercial_item(item: CommercialProduct, catalog: list[CommercialProduct] | None = None) -> dict:
    payload = public_detail(item, catalog)
    payload.update(
        {
            "product_code": item.product_code,
            "delivery_status": item.delivery_status,
            "canonical_dependencies": item.canonical_dependencies,
            "source_dependencies": item.source_dependencies,
            "missing_source_dependencies": item.missing_source_dependencies,
            "blocked_reason": item.blocked_reason,
            "commercial_priority": item.commercial_priority,
            "published_count": len(item.published_measures),
            "equation_count": len(item.ieso_equation_relationships),
            "derived_count": len(item.derived_measures),
            "modelled_count": len(item.modelled_measures),
            "commercial_readiness": commercial_readiness(
                data_available=item.data_available,
                api_available=item.api_available,
                delivery_status=item.delivery_status,
                lifecycle=item.lifecycle,
            ),
        }
    )
    return payload
