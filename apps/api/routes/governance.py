from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.metadata.glossary import resolve_term
from data_platform.models.catalog import DataProduct
from data_platform.models.quality import QualityRuleResult
from data_platform.models.semantic import CanonicalDataElement, DataElement, FieldElementMap, GlossaryTerm, TermRelation
from data_platform.models.source import SourceIngestion

router = APIRouter(prefix="/governance")


@router.get("/glossary", tags=["Business Glossary"])
def list_glossary(q: str | None = None, domain: str | None = None, db: Session = Depends(get_db)) -> dict:
    stmt = select(GlossaryTerm).order_by(GlossaryTerm.term)
    if domain:
        stmt = stmt.where(GlossaryTerm.domain == domain)
    rows = db.scalars(stmt).all()
    if q:
        like = q.lower()
        rows = [
            row
            for row in rows
            if like in row.term.lower()
            or like in row.slug.lower()
            or like in row.definition.lower()
            or like in (row.preferred_term or "").lower()
        ]
    return {
        "data": [
            {
                "slug": row.slug,
                "term": row.term,
                "preferred_term": row.preferred_term,
                "definition": row.definition,
                "business_definition": row.business_definition,
                "technical_definition": row.technical_definition,
                "source_definition": row.source_definition,
                "canonical_definition": row.canonical_definition,
                "domain": row.domain,
                "subdomain": row.subdomain,
                "source_authority": row.source_authority,
                "status": row.status,
                "owner": row.owner,
                "steward": row.steward,
            }
            for row in rows
        ]
    }


@router.get("/glossary/resolve", tags=["Business Glossary"])
def glossary_resolve(q: str = Query(...), db: Session = Depends(get_db)) -> dict:
    hit = resolve_term(db, q)
    if hit is None:
        raise HTTPException(status_code=404, detail=f"No glossary term resolved for: {q}")
    return hit


@router.get("/glossary/{slug}", tags=["Business Glossary"])
def glossary_term(slug: str, db: Session = Depends(get_db)) -> dict:
    term = db.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == slug))
    if term is None:
        raise HTTPException(status_code=404, detail=f"Glossary term not found: {slug}")
    relations = db.scalars(
        select(TermRelation).where(or_(TermRelation.from_term_id == term.id, TermRelation.to_term_id == term.id))
    ).all()
    related = []
    for rel in relations:
        other_id = rel.to_term_id if rel.from_term_id == term.id else rel.from_term_id
        other = db.get(GlossaryTerm, other_id)
        if other:
            related.append(
                {
                    "slug": other.slug,
                    "term": other.term,
                    "relation_type": rel.relation_type,
                    "notes": rel.notes,
                    "direction": "outgoing" if rel.from_term_id == term.id else "incoming",
                }
            )
    return {
        "slug": term.slug,
        "term": term.term,
        "preferred_term": term.preferred_term,
        "business_definition": term.business_definition,
        "technical_definition": term.technical_definition,
        "source_definition": term.source_definition,
        "canonical_definition": term.canonical_definition,
        "domain": term.domain,
        "subdomain": term.subdomain,
        "source_authority": term.source_authority,
        "status": term.status,
        "owner": term.owner,
        "steward": term.steward,
        "related_terms": related,
    }


@router.get("/dictionary", tags=["Data Dictionary"])
def dictionary(db: Session = Depends(get_db)) -> dict:
    fields = db.scalars(select(DataElement).order_by(DataElement.source_field_name)).all()
    canonical = db.scalars(select(CanonicalDataElement).order_by(CanonicalDataElement.slug)).all()
    mappings = db.scalars(select(FieldElementMap)).all()
    return {
        "fields": [
            {
                "id": str(row.id),
                "source_dataset_id": str(row.source_dataset_id),
                "source_field_name": row.source_field_name,
                "canonical_field_name": row.canonical_field_name,
                "display_name": row.display_name,
                "physical_data_type": row.physical_data_type,
                "canonical_data_type": row.canonical_data_type,
                "unit": row.unit,
                "grain": row.grain,
                "source_definition": row.source_definition,
                "canonical_definition": row.canonical_definition,
                "is_key": row.is_key,
                "is_measure": row.is_measure,
                "is_dimension": row.is_dimension,
                "schema_version": row.schema_version,
                "status": row.status,
            }
            for row in fields
        ],
        "canonical_elements": [
            {
                "slug": row.slug,
                "display_name": row.display_name,
                "description": row.description,
                "canonical_data_type": row.canonical_data_type,
                "unit": row.unit,
                "domain": row.domain,
            }
            for row in canonical
        ],
        "mappings": [
            {
                "data_element_id": str(row.data_element_id),
                "canonical_element_id": str(row.canonical_element_id),
                "mapping_type": row.mapping_type,
                "version": row.version,
            }
            for row in mappings
        ],
    }


@router.get("/quality", tags=["Data Quality"])
def quality_overview(db: Session = Depends(get_db)) -> dict:
    products = db.scalars(select(DataProduct).order_by(DataProduct.slug)).all()
    latest = db.scalar(select(SourceIngestion).order_by(SourceIngestion.started_at.desc()).limit(1))
    results = []
    if latest:
        results = db.scalars(
            select(QualityRuleResult).where(QualityRuleResult.source_ingestion_id == latest.id)
        ).all()
    return {
        "products": [
            {
                "slug": product.slug,
                "name": product.name,
                "product_health": product.product_health,
                "product_maturity": getattr(product, "product_maturity", None),
                "product_coverage": getattr(product, "product_coverage", None),
                "product_status": product.product_status,
            }
            for product in products
        ],
        "latest_ingestion_id": str(latest.id) if latest else None,
        "latest_ingestion_status": latest.status if latest else None,
        "results": [
            {
                "rule_id": row.rule_id,
                "rule_name": row.rule_name,
                "dimension": row.dimension,
                "severity": row.severity,
                "result": row.result,
                "message": row.message,
            }
            for row in results
        ],
    }
