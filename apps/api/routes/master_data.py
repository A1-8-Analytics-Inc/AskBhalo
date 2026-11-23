from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.master_data.identity import KIND_ELECTRICITY_DISTRIBUTOR, organization_canonical_id, slugify_org
from data_platform.master_data.resolution import apply_resolution_action
from data_platform.models.organization import (
    Organization,
    OrganizationAlias,
    OrganizationRelationship,
    OrganizationResolution,
    RateClass,
    ServiceTerritory,
)
from data_platform.models.semantic import SemanticEdge
from data_platform.models.source import SourceDataset

router = APIRouter(prefix="/master-data", tags=["Master Data"])


class ResolutionActionBody(BaseModel):
    organization_id: str | None = None
    alias: str | None = None
    alias_type: str = "SOURCE_VARIANT"
    notes: str | None = None
    legal_name: str | None = None


def _org_out(db: Session, org: Organization) -> dict:
    aliases = db.scalars(select(OrganizationAlias).where(OrganizationAlias.organization_id == org.id)).all()
    rels = db.scalars(
        select(OrganizationRelationship).where(
            or_(
                OrganizationRelationship.from_organization_id == org.id,
                OrganizationRelationship.to_organization_id == org.id,
            )
        )
    ).all()
    territories = db.scalars(select(ServiceTerritory).where(ServiceTerritory.organization_id == org.id)).all()
    unresolved = db.scalar(
        select(func.count()).select_from(OrganizationResolution).where(
            OrganizationResolution.suggested_organization_id == org.id,
            OrganizationResolution.status.in_(["AMBIGUOUS", "UNMATCHED", "PROBABLE"]),
        )
    )
    oeb_sources = [
        row.slug
        for row in db.scalars(select(SourceDataset).where(SourceDataset.identity_key.like("oeb:%"))).all()[:8]
    ]
    return {
        "id": str(org.id),
        "canonical_id": org.canonical_id,
        "slug": org.slug,
        "legal_name": org.legal_name,
        "operating_name": org.operating_name,
        "display_name": org.display_name,
        "organization_type": org.organization_type,
        "energy_type": org.energy_type,
        "current_status": org.current_status,
        "regulatory_status": org.regulatory_status,
        "oeb_identifier": org.oeb_identifier,
        "licence_identifier": org.licence_identifier,
        "website": org.website,
        "successor_organization_id": str(org.successor_organization_id) if org.successor_organization_id else None,
        "predecessor_organization_id": str(org.predecessor_organization_id) if org.predecessor_organization_id else None,
        "aliases": [
            {
                "alias": row.alias,
                "alias_type": row.alias_type,
                "source_publisher": row.source_publisher,
                "valid_from": row.valid_from,
                "valid_to": row.valid_to,
                "confidence": row.confidence,
                "status": row.status,
            }
            for row in aliases
        ],
        "alias_count": len(aliases),
        "historical_names": [row.alias for row in aliases if row.alias_type in {"HISTORICAL_NAME", "LEGACY_NAME"}],
        "relationships": [
            {
                "from_id": str(row.from_organization_id),
                "to_id": str(row.to_organization_id),
                "relationship_type": row.relationship_type,
                "effective_from": row.effective_from,
                "effective_to": row.effective_to,
            }
            for row in rels
        ],
        "service_territories": [{"name": row.name, "energy_type": row.energy_type, "geometry_available": row.geometry_available} for row in territories],
        "oeb_sources": oeb_sources,
        "unresolved_issues": int(unresolved or 0),
        "match_confidence": "high" if org.current_status == "ACTIVE" else "historical",
    }


@router.get("/organizations")
def list_organizations(
    organization_type: str | None = None,
    status: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Organization).order_by(Organization.display_name)
    if organization_type:
        stmt = stmt.where(Organization.organization_type == organization_type)
    if status:
        stmt = stmt.where(Organization.current_status == status)
    rows = db.scalars(stmt).all()
    if q:
        like = q.lower()
        rows = [row for row in rows if like in row.display_name.lower() or like in row.legal_name.lower() or like in row.canonical_id.lower()]
    return {"data": [_org_out(db, row) for row in rows], "count": len(rows)}


@router.get("/organizations/{org_id}")
def get_organization(org_id: str, db: Session = Depends(get_db)) -> dict:
    org = _get_org(db, org_id)
    payload = _org_out(db, org)
    payload["graph"] = [
        {
            "source_entity_type": edge.source_entity_type,
            "source_entity_id": edge.source_entity_id,
            "relationship_type": edge.relationship_type,
            "target_entity_type": edge.target_entity_type,
            "target_entity_id": edge.target_entity_id,
        }
        for edge in db.scalars(
            select(SemanticEdge).where(
                or_(SemanticEdge.source_entity_id == org.canonical_id, SemanticEdge.target_entity_id == org.canonical_id)
            )
        )
    ]
    return payload


@router.get("/aliases")
def list_aliases(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(OrganizationAlias).order_by(OrganizationAlias.alias)).all()
    orgs = {str(row.id): row for row in db.scalars(select(Organization))}
    return {
        "data": [
            {
                "alias": row.alias,
                "alias_type": row.alias_type,
                "organization": orgs[str(row.organization_id)].display_name if str(row.organization_id) in orgs else None,
                "canonical_id": orgs[str(row.organization_id)].canonical_id if str(row.organization_id) in orgs else None,
                "source_publisher": row.source_publisher,
                "valid_from": row.valid_from,
                "valid_to": row.valid_to,
                "status": row.status,
            }
            for row in rows
        ]
    }


@router.get("/rate-classes")
def list_rate_classes(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(RateClass).order_by(RateClass.display_name)).all()
    return {
        "data": [
            {
                "canonical_id": row.canonical_id,
                "canonical_name": row.canonical_name,
                "display_name": row.display_name,
                "energy_type": row.energy_type,
                "customer_segment": row.customer_segment,
                "demand_threshold": row.demand_threshold,
                "confidentiality_omission": row.confidentiality_omission,
                "source_definition": row.source_definition,
            }
            for row in rows
        ]
    }


@router.get("/service-territories")
def list_territories(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ServiceTerritory).order_by(ServiceTerritory.name)).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "name": row.name,
                "energy_type": row.energy_type,
                "organization_id": str(row.organization_id) if row.organization_id else None,
                "source_version": row.source_version,
                "geometry_version": row.geometry_version,
                "geometry_available": row.geometry_available,
                "effective_from": row.effective_from,
                "effective_to": row.effective_to,
                "notes": row.notes,
                "status": row.status,
            }
            for row in rows
        ]
    }


@router.get("/resolution-queue")
def resolution_queue(status: str | None = None, db: Session = Depends(get_db)) -> dict:
    stmt = select(OrganizationResolution).order_by(OrganizationResolution.created_at.desc())
    if status:
        stmt = stmt.where(OrganizationResolution.status == status)
    else:
        stmt = stmt.where(OrganizationResolution.status.in_(["AMBIGUOUS", "UNMATCHED", "PROBABLE"]))
    rows = db.scalars(stmt).all()
    return {"data": [_resolution_out(db, row) for row in rows], "count": len(rows)}


@router.post("/resolution-queue/{item_id}/approve")
def approve_resolution(item_id: str, body: ResolutionActionBody, db: Session = Depends(get_db)) -> dict:
    row = _queue_item(db, item_id)
    apply_resolution_action(db, row, "APPROVE", organization_id=body.organization_id, notes=body.notes)
    db.flush()
    return _resolution_out(db, row)


@router.post("/resolution-queue/{item_id}/reject")
def reject_resolution(item_id: str, body: ResolutionActionBody, db: Session = Depends(get_db)) -> dict:
    row = _queue_item(db, item_id)
    apply_resolution_action(db, row, "REJECT", notes=body.notes)
    db.flush()
    return _resolution_out(db, row)


@router.post("/resolution-queue/{item_id}/create-alias")
def create_alias_resolution(item_id: str, body: ResolutionActionBody, db: Session = Depends(get_db)) -> dict:
    row = _queue_item(db, item_id)
    apply_resolution_action(
        db,
        row,
        "CREATE_ALIAS",
        organization_id=body.organization_id,
        alias=body.alias,
        alias_type=body.alias_type,
        notes=body.notes,
    )
    db.flush()
    return _resolution_out(db, row)


@router.post("/resolution-queue/{item_id}/create-organization")
def create_org_resolution(item_id: str, body: ResolutionActionBody, db: Session = Depends(get_db)) -> dict:
    row = _queue_item(db, item_id)
    name = body.legal_name or row.source_value
    canonical = organization_canonical_id(KIND_ELECTRICITY_DISTRIBUTOR, name)
    existing = db.scalar(select(Organization).where(Organization.canonical_id == canonical))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Canonical utility already exists for this name.")
    org = Organization(
        canonical_id=canonical,
        slug=slugify_org(name),
        legal_name=name,
        operating_name=name,
        display_name=name,
        organization_type="electricity_distributor",
        energy_type="electricity",
        current_status="ACTIVE",
        regulatory_status="unknown",
    )
    db.add(org)
    db.flush()
    apply_resolution_action(db, row, "APPROVE", organization_id=str(org.id), notes=body.notes)
    db.flush()
    return _resolution_out(db, row)


@router.post("/resolution-queue/{item_id}/defer")
def defer_resolution(item_id: str, body: ResolutionActionBody, db: Session = Depends(get_db)) -> dict:
    row = _queue_item(db, item_id)
    apply_resolution_action(db, row, "DEFER", notes=body.notes)
    db.flush()
    return _resolution_out(db, row)


def _get_org(db: Session, org_id: str) -> Organization:
    from uuid import UUID

    org = None
    try:
        org = db.get(Organization, UUID(org_id))
    except ValueError:
        org = None
    if org is None:
        org = db.scalar(
            select(Organization).where(or_(Organization.canonical_id == org_id, Organization.slug == org_id))
        )
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


def _queue_item(db: Session, item_id: str) -> OrganizationResolution:
    from uuid import UUID

    try:
        row = db.get(OrganizationResolution, UUID(item_id))
    except ValueError:
        row = None
    if row is None:
        raise HTTPException(status_code=404, detail="Resolution item not found")
    return row


def _resolution_out(db: Session, row: OrganizationResolution) -> dict:
    org = db.get(Organization, row.suggested_organization_id) if row.suggested_organization_id else None
    return {
        "id": str(row.id),
        "source_value": row.source_value,
        "normalized_value": row.normalized_value,
        "source_publisher": row.source_publisher,
        "source_dataset": row.source_dataset,
        "suggested_organization": org.display_name if org else None,
        "suggested_organization_id": str(row.suggested_organization_id) if row.suggested_organization_id else None,
        "confidence": row.confidence,
        "evidence": row.evidence,
        "status": row.status,
        "deferred": row.deferred,
        "reviewer_notes": row.reviewer_notes,
    }
