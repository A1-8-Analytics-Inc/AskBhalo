"""Governed organization resolution. Exact and alias matches may be MATCHED.

Fuzzy similarity never auto-approves. Multiple candidates become AMBIGUOUS.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from data_platform.master_data.identity import normalize_org_name
from data_platform.models.organization import Organization, OrganizationAlias, OrganizationResolution

MATCHED = "MATCHED"
PROBABLE = "PROBABLE"
AMBIGUOUS = "AMBIGUOUS"
UNMATCHED = "UNMATCHED"
REJECTED = "REJECTED"

TRUSTED_JOIN_STATUSES = {MATCHED}


def classify_org_match(exact_orgs, alias_orgs) -> tuple[str, str, object | None, str]:
    org_ids = _unique_org_ids(list(exact_orgs) + list(alias_orgs))
    if len(org_ids) == 1:
        evidence = "exact_name" if exact_orgs else "known_alias"
        return MATCHED, "high", org_ids[0], evidence
    if len(org_ids) > 1:
        return AMBIGUOUS, "low", None, "multiple_canonical_candidates"
    return UNMATCHED, "none", None, "no_exact_or_alias_match"


def resolve_organization(
    session: Session,
    source_value: str,
    *,
    source_publisher: str,
    source_dataset: str | None = None,
    persist: bool = True,
) -> OrganizationResolution:
    normalized = normalize_org_name(source_value)
    exact = _exact_candidates(session, source_value, normalized)
    alias = _alias_candidates(session, source_value, normalized)
    org_ids = _unique_org_ids(exact + alias)
    status, confidence, suggested, evidence = classify_org_match(exact, alias)

    existing = session.scalar(
        select(OrganizationResolution).where(
            OrganizationResolution.source_publisher == source_publisher,
            OrganizationResolution.normalized_value == normalized,
            OrganizationResolution.source_dataset == source_dataset,
        )
    )
    if existing and existing.status in {MATCHED, REJECTED} and existing.reviewed_at:
        return existing
    row = existing or OrganizationResolution(
        source_value=source_value,
        normalized_value=normalized,
        source_publisher=source_publisher,
        source_dataset=source_dataset,
    )
    row.source_value = source_value
    row.suggested_organization_id = suggested
    row.status = status
    row.confidence = confidence
    row.evidence = evidence
    if persist and existing is None:
        session.add(row)
        session.flush()
    return row


def apply_resolution_action(
    session: Session,
    row: OrganizationResolution,
    action: str,
    *,
    organization_id=None,
    alias: str | None = None,
    alias_type: str = "SOURCE_VARIANT",
    notes: str | None = None,
) -> OrganizationResolution:
    if isinstance(organization_id, str):
        from uuid import UUID

        organization_id = UUID(organization_id)
    if action == "APPROVE":
        if row.suggested_organization_id is None and organization_id is None:
            raise ValueError("Approve requires a suggested or explicit organization.")
        if row.status == AMBIGUOUS and organization_id is None:
            raise ValueError("Ambiguous matches cannot be approved without choosing an organization.")
        row.suggested_organization_id = organization_id or row.suggested_organization_id
        row.status = MATCHED
        row.confidence = "high"
        row.reviewed_at = now
        row.deferred = False
    elif action == "REJECT":
        row.status = REJECTED
        row.reviewed_at = now
        row.deferred = False
    elif action == "DEFER":
        row.deferred = True
        row.reviewer_notes = notes or row.reviewer_notes
    elif action == "CREATE_ALIAS":
        org_id = organization_id or row.suggested_organization_id
        if org_id is None:
            raise ValueError("Create alias requires an organization.")
        session.add(
            OrganizationAlias(
                organization_id=org_id,
                alias=alias or row.source_value,
                alias_type=alias_type,
                source_publisher=row.source_publisher,
                source_dataset=row.source_dataset,
                confidence="high",
                status="active",
            )
        )
        row.suggested_organization_id = org_id
        row.status = MATCHED
        row.confidence = "high"
        row.evidence = f"alias:{alias_type}"
        row.reviewed_at = now
    elif action == "CREATE_NEW_ORGANIZATION":
        raise ValueError("Create new organization is handled by the API layer.")
    else:
        raise ValueError(f"Unknown resolution action: {action}")
    row.reviewer_notes = notes or row.reviewer_notes
    return row


def _exact_candidates(session: Session, raw: str, normalized: str) -> list[Organization]:
    rows = session.scalars(select(Organization)).all()
    hits = []
    for row in rows:
        names = {row.legal_name, row.operating_name, row.display_name}
        if raw in names or normalize_org_name(row.legal_name) == normalized:
            hits.append(row)
            continue
        if row.operating_name and normalize_org_name(row.operating_name) == normalized:
            hits.append(row)
        elif row.display_name and normalize_org_name(row.display_name) == normalized:
            hits.append(row)
    return hits


def _alias_candidates(session: Session, raw: str, normalized: str) -> list[Organization]:
    aliases = session.scalars(
        select(OrganizationAlias).where(
            OrganizationAlias.status == "active",
            or_(OrganizationAlias.alias == raw, OrganizationAlias.alias.ilike(raw)),
        )
    ).all()
    org_ids = {row.organization_id for row in aliases}
    for row in session.scalars(select(OrganizationAlias).where(OrganizationAlias.status == "active")):
        if normalize_org_name(row.alias) == normalized:
            org_ids.add(row.organization_id)
    if not org_ids:
        return []
    return list(session.scalars(select(Organization).where(Organization.id.in_(org_ids))))


def _unique_org_ids(orgs: list[Organization]) -> list:
    seen = []
    ids = set()
    for org in orgs:
        if org.id not in ids:
            ids.add(org.id)
            seen.append(org.id)
    return seen
