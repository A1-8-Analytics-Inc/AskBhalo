"""Internal Increment 03.2 portfolio, contracts, formulas, settlement, backlog."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.models.canonical import (
    CanonicalField,
    CanonicalPhysicalAsset,
    CanonicalProduct,
    ConsumerProduct,
    ImplementationBacklogItem,
    MetricFormula,
    MetricSettlementCrosswalk,
    ProhibitedCalculation,
    SettlementEquation,
    SourceFieldMapping,
)
from data_platform.commercial.catalogue import admin_commercial_item, list_commercial_products
from data_platform.metadata.increment041.commercial import commercial_readiness, split_csv
from data_platform.models.catalog import DataProduct, Metric

router = APIRouter(prefix="/portfolio", tags=["IESO Product Portfolio"])


def _product_out(row: CanonicalProduct, db: Session) -> dict:
    assets = db.scalars(
        select(CanonicalPhysicalAsset).where(CanonicalPhysicalAsset.canonical_product_id == row.id)
    ).all()
    fields = db.scalars(select(CanonicalField).where(CanonicalField.canonical_product_id == row.id)).all()
    return {
        "code": row.code,
        "slug": row.slug,
        "name": row.name,
        "purpose": row.purpose,
        "grain": row.grain,
        "native_grains": row.native_grains,
        "business_key_notes": row.business_key_notes,
        "vintage_strategy": row.vintage_strategy,
        "population_scope": row.population_scope,
        "status": row.status,
        "commercial_exposed": row.commercial_exposed,
        "contract_path": row.contract_path,
        "physical_assets": [
            {
                "slug": a.slug,
                "name": a.name,
                "physical_table": a.physical_table,
                "grain": a.grain,
                "native_grain": a.native_grain,
                "business_key": a.business_key,
                "vintage_in_business_key": a.vintage_in_business_key,
                "lifecycle": a.lifecycle,
                "notes": a.notes,
            }
            for a in assets
        ],
        "field_count": len(fields),
    }


def _field_out(row: CanonicalField, mappings: list[SourceFieldMapping]) -> dict:
    related = [m for m in mappings if m.canonical_field == row.canonical_field]
    return {
        "canonical_field": row.canonical_field,
        "business_name": row.business_name,
        "technical_name": row.technical_name,
        "description": row.description,
        "field_role": row.field_role,
        "value_origin": row.value_origin,
        "metric_classification": row.metric_classification,
        "source_publisher": row.source_publisher,
        "source_dataset": row.source_dataset,
        "source_field": row.source_field,
        "source_definition": row.source_definition,
        "ask_bhalo_definition": row.ask_bhalo_definition,
        "data_type": row.data_type,
        "unit": row.unit,
        "grain": row.grain,
        "primary_key": row.primary_key,
        "natural_key": row.natural_key,
        "formula": row.formula,
        "formula_version": row.formula_version,
        "join_rule": row.join_rule,
        "quality_rules": row.quality_rules,
        "downstream_products": row.downstream_products,
        "commercial_status": row.commercial_status,
        "population_scope": row.population_scope,
        "verification": [
            {
                "source_dataset_identity": m.source_dataset_identity,
                "source_field_name": m.source_field_name,
                "verification_status": m.verification_status,
                "verified_from": m.verified_from,
            }
            for m in related
        ],
    }


@router.get("")
def portfolio_overview(db: Session = Depends(get_db)) -> dict:
    products = db.scalars(select(CanonicalProduct).order_by(CanonicalProduct.code)).all()
    consumers = db.scalars(select(ConsumerProduct).order_by(ConsumerProduct.product_code)).all()
    commercial = list_commercial_products(db)
    demand = db.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    return {
        "canonical_products": [_product_out(row, db) for row in products],
        "consumer_product_count": len(consumers),
        "published_or_beta_exposed": sum(1 for row in consumers if row.commercial_exposed),
        "commercial_visible_count": sum(1 for item in commercial if item.commercial_visible),
        "data_available_count": sum(1 for item in commercial if item.data_available),
        "api_available_count": sum(1 for item in commercial if item.api_available),
        "download_available_count": sum(1 for item in commercial if item.download_available),
        "by_status": _counts(consumers, "status"),
        "by_lifecycle": _counts(consumers, "lifecycle"),
        "by_delivery_status": _counts(consumers, "delivery_status"),
        "ontario_electricity_demand": {
            "lifecycle": getattr(demand, "lifecycle", None),
            "commercial_visible": bool(getattr(demand, "commercial_visible", False)),
            "data_available": bool(getattr(demand, "data_available", False)),
            "api_available": bool(getattr(demand, "api_available", False)),
            "download_available": bool(getattr(demand, "download_available", False)),
        }
        if demand is not None
        else None,
        "commercial_products": [admin_commercial_item(item, commercial) for item in commercial],
    }


@router.get("/canonical-products")
def canonical_products(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(CanonicalProduct).order_by(CanonicalProduct.code)).all()
    return {"data": [_product_out(row, db) for row in rows], "count": len(rows)}


@router.get("/canonical-products/{slug}")
def canonical_product_detail(slug: str, db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(CanonicalProduct).where(CanonicalProduct.slug == slug))
    if row is None:
        raise HTTPException(404, "canonical product not found")
    fields = db.scalars(
        select(CanonicalField).where(CanonicalField.canonical_product_id == row.id).order_by(CanonicalField.canonical_field)
    ).all()
    mappings = db.scalars(select(SourceFieldMapping).where(SourceFieldMapping.canonical_product == slug)).all()
    payload = _product_out(row, db)
    payload["fields"] = [_field_out(field, mappings) for field in fields]
    return payload


@router.get("/consumer-products")
def consumer_products(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ConsumerProduct).order_by(ConsumerProduct.product_code)).all()
    return {"data": [_consumer_out(row) for row in rows], "count": len(rows)}


@router.get("/commercial-products")
def commercial_products(db: Session = Depends(get_db)) -> dict:
    rows = list_commercial_products(db)
    return {"data": [admin_commercial_item(item, rows) for item in rows], "count": len(rows)}


@router.get("/formulas")
def formulas(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(MetricFormula).order_by(MetricFormula.metric_slug)).all()
    return {"data": [_formula_out(row) for row in rows], "count": len(rows)}


@router.get("/settlement-equations")
def settlement_equations(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(SettlementEquation).order_by(SettlementEquation.charge_type)).all()
    return {"data": [_equation_out(row) for row in rows], "count": len(rows)}


@router.get("/settlement-crosswalk")
def settlement_crosswalk(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(MetricSettlementCrosswalk)).all()
    return {"data": [_crosswalk_out(row) for row in rows], "count": len(rows)}


@router.get("/reproducibility")
def reproducibility_matrix(db: Session = Depends(get_db)) -> dict:
    products = db.scalars(select(ConsumerProduct).order_by(ConsumerProduct.product_code)).all()
    metrics = db.scalars(select(Metric).where(Metric.classification.is_not(None))).all()
    return {
        "products": [
            {
                "product": row.name,
                "status": row.status,
                "classification_mix": {
                    "published": row.published_metrics,
                    "ieso_equations": row.ieso_equations,
                    "derived": row.derived_metrics,
                },
                "commercial_reproducibility": row.commercial_reproducibility,
                "settlement_reproducibility": row.settlement_reproducibility,
            }
            for row in products
        ],
        "metrics": [
            {
                "metric": row.slug,
                "classification": row.classification,
                "public_reproducibility": row.reproducibility_status,
                "settlement_reproducibility": row.settlement_reproducibility,
            }
            for row in metrics
        ],
    }


@router.get("/prohibited-calculations")
def prohibited(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ProhibitedCalculation).order_by(ProhibitedCalculation.key)).all()
    return {
        "data": [
            {
                "key": row.key,
                "name": row.name,
                "description": row.description,
                "left_concept": row.left_concept,
                "right_concept": row.right_concept,
                "forbidden_claim": row.forbidden_claim,
                "active": row.active,
            }
            for row in rows
        ]
    }


@router.get("/dependencies")
def dependency_matrix(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ConsumerProduct).order_by(ConsumerProduct.product_code)).all()
    return {
        "data": [
            {
                "product": row.name,
                "canonical_products": row.canonical_products,
                "source_families": row.source_families,
                "missing_sources": row.missing_sources,
                "existing_coverage": row.existing_coverage,
                "status": row.status,
            }
            for row in rows
        ]
    }


@router.get("/backlog")
def backlog(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(ImplementationBacklogItem).order_by(
            ImplementationBacklogItem.commercial_priority, ImplementationBacklogItem.backlog_id
        )
    ).all()
    return {
        "data": [
            {
                "backlog_id": row.backlog_id,
                "commercial_priority": row.commercial_priority,
                "product": row.product,
                "canonical_product": row.canonical_product,
                "source_dataset": row.source_dataset,
                "work_type": row.work_type,
                "dependencies": row.dependencies,
                "acceptance_criteria": row.acceptance_criteria,
                "status": row.status,
            }
            for row in rows
        ]
    }


def _counts(rows, attr: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        key = getattr(row, attr)
        out[key] = out.get(key, 0) + 1
    return out


def _consumer_out(row: ConsumerProduct) -> dict:
    delivery = getattr(row, "delivery_status", None) or ("WAITING_ON_SOURCE" if row.status == "BLOCKED" else "ON_TRACK")
    return {
        "product_code": row.product_code,
        "product_id": row.product_id,
        "name": row.name,
        "description": row.description,
        "product_family": row.product_family,
        "catalogue_family": getattr(row, "catalogue_family", None),
        "status": row.status,
        "lifecycle": getattr(row, "lifecycle", None),
        "delivery_status": delivery,
        "source_families": row.source_families,
        "source_dependencies": row.source_families,
        "canonical_products": row.canonical_products,
        "canonical_dependencies": row.canonical_products,
        "published_metrics": row.published_metrics,
        "ieso_equations": row.ieso_equations,
        "derived_metrics": row.derived_metrics,
        "commercial_reproducibility": row.commercial_reproducibility,
        "settlement_reproducibility": row.settlement_reproducibility,
        "grain": row.grain,
        "known_limitations": row.known_limitations,
        "prohibited_claims": row.prohibited_claims,
        "commercial_priority": row.commercial_priority,
        "commercial_exposed": row.commercial_exposed,
        "commercial_visible": bool(getattr(row, "commercial_visible", False)),
        "data_available": bool(getattr(row, "data_available", False)),
        "api_available": bool(getattr(row, "api_available", False)),
        "download_available": bool(getattr(row, "download_available", False)),
        "missing_sources": row.missing_sources,
        "missing_source_dependencies": row.missing_sources,
        "blocked_reason": row.missing_sources if delivery in {"BLOCKED", "WAITING_ON_SOURCE"} else None,
        "existing_coverage": row.existing_coverage,
        "claim_types": row.claim_types,
        "customer_problem": getattr(row, "customer_problem", None),
        "intended_users": getattr(row, "intended_users", None),
        "published_count": len(split_csv(row.published_metrics)),
        "equation_count": len(split_csv(row.ieso_equations)),
        "derived_count": len(split_csv(row.derived_metrics)),
        "modelled_count": 0,
        "commercial_readiness": commercial_readiness(
            data_available=bool(getattr(row, "data_available", False)),
            api_available=bool(getattr(row, "api_available", False)),
            delivery_status=delivery,
            lifecycle=getattr(row, "lifecycle", None) or "DATA_CONTRACTED",
        ),
    }


def _formula_out(row: MetricFormula) -> dict:
    return {
        "metric": row.metric_slug,
        "classification": row.classification,
        "formula": row.formula,
        "formula_version": row.formula_version,
        "unit": row.unit,
        "grain": row.grain,
        "null_rule": row.null_rule,
        "denominator_rule": row.denominator_rule,
        "join_rule": row.join_rule,
        "methodology_owner": row.methodology_owner,
        "sign_semantics": row.sign_semantics,
        "reproducibility": row.reproducibility,
    }


def _equation_out(row: SettlementEquation) -> dict:
    return {
        "equation_id": row.equation_id,
        "charge_type": row.charge_type,
        "charge_type_name": row.charge_type_name,
        "market_version": row.market_version,
        "status": row.status,
        "reproducibility_status": row.reproducibility_status,
        "required_public_inputs": row.required_public_inputs,
        "required_nonpublic_inputs": row.required_nonpublic_inputs,
        "related_products": row.related_products,
        "notes": row.notes,
        "equation_text": row.equation_text,
        "document_issue": row.document_issue,
    }


def _crosswalk_out(row: MetricSettlementCrosswalk) -> dict:
    return {
        "metric": row.metric_slug,
        "canonical_product": row.canonical_product,
        "charge_type": row.charge_type,
        "relationship_type": row.relationship_type,
        "equation_classification": row.equation_classification,
        "public_reproducibility": row.public_reproducibility,
        "settlement_claim_allowed": row.settlement_claim_allowed,
        "missing_public_inputs": row.missing_public_inputs,
        "settlement_resolution": row.settlement_resolution,
    }
