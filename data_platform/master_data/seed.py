from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.master_data.identity import (
    KIND_ELECTRICITY_DISTRIBUTOR,
    KIND_ENERGY_REGULATOR,
    organization_canonical_id,
    slugify_org,
)
from data_platform.master_data.ontario_ldcs import (
    CURRENT_ELECTRICITY_DISTRIBUTORS,
    GENERIC_RATE_CLASSES,
    KNOWN_ALIASES,
    KNOWN_RELATIONSHIPS,
    UNRESOLVED_HISTORICAL_NAMES,
)
from data_platform.master_data.resolution import UNMATCHED, resolve_organization
from data_platform.models.geography import Geography
from data_platform.models.organization import (
    Organization,
    OrganizationAlias,
    OrganizationRelationship,
    OrganizationResolution,
    RateClass,
    ServiceTerritory,
)
from data_platform.models.source import SourceDataset


def seed_utility_master(session: Session) -> dict[str, Organization]:
    orgs: dict[str, Organization] = {}
    regulator = _upsert_org(
        session,
        legal_name="Ontario Energy Board",
        kind=KIND_ENERGY_REGULATOR,
        organization_type="energy_regulator",
        energy_type="electricity_and_natural_gas",
        website="https://www.oeb.ca",
        regulatory_status="regulator",
    )
    orgs[regulator.legal_name] = regulator
    _ensure_alias(session, regulator, "OEB", "ABBREVIATION", "oeb", None)

    for name in CURRENT_ELECTRICITY_DISTRIBUTORS:
        org = _upsert_org(
            session,
            legal_name=name,
            kind=KIND_ELECTRICITY_DISTRIBUTOR,
            organization_type="electricity_distributor",
            energy_type="electricity",
            regulatory_status="licensed",
        )
        orgs[name] = org
        _ensure_alias(session, org, name, "LEGAL_NAME", "oeb", "rrr_2_1_2")
        resolve_organization(
            session,
            name,
            source_publisher="oeb",
            source_dataset="rrr_2_1_2_customers_connections",
            persist=True,
        )

    for successor_name, alias, alias_type in KNOWN_ALIASES:
        successor = orgs.get(successor_name)
        if successor is None:
            continue
        if alias_type == "HISTORICAL_NAME":
            predecessor = _upsert_org(
                session,
                legal_name=alias,
                kind=KIND_ELECTRICITY_DISTRIBUTOR,
                organization_type="electricity_distributor",
                energy_type="electricity",
                regulatory_status="historical",
                current_status="MERGED",
                successor_id=successor.id,
            )
            successor.predecessor_organization_id = successor.predecessor_organization_id or predecessor.id
            orgs[alias] = predecessor
            _ensure_alias(session, predecessor, alias, "LEGAL_NAME", "oeb", "rrr_2_1_2")
            _ensure_alias(session, predecessor, alias, "HISTORICAL_NAME", "oeb", "rrr_2_1_2")
            resolve_organization(session, alias, source_publisher="oeb", source_dataset="rrr_2_1_2_customers_connections")
            continue
        _ensure_alias(session, successor, alias, alias_type, "oeb", "rrr_2_1_2")
        resolve_organization(session, alias, source_publisher="oeb", source_dataset="rrr_2_1_2_customers_connections")

    for from_name, to_name, rel_type, year in KNOWN_RELATIONSHIPS:
        source = orgs.get(from_name)
        target = orgs.get(to_name)
        if source is None or target is None:
            continue
        _ensure_relationship(session, source, target, rel_type, year)
        inverse = {
            "MERGED_INTO": "SUCCESSOR_OF",
            "ACQUIRED_BY": "SUCCESSOR_OF",
            "RENAMED_TO": "SUCCESSOR_OF",
        }.get(rel_type)
        if inverse:
            _ensure_relationship(session, target, source, "PREDECESSOR_OF", year)

    for name in UNRESOLVED_HISTORICAL_NAMES:
        resolve_organization(session, name, source_publisher="oeb", source_dataset="rrr_2_1_2_customers_connections")
        row = session.scalar(
            select(OrganizationResolution).where(
                OrganizationResolution.source_value == name,
                OrganizationResolution.source_publisher == "oeb",
            )
        )
        if row is not None and row.status != "MATCHED":
            row.status = UNMATCHED
            row.evidence = "historical_name_without_governed_successor"

    _seed_rate_classes(session)
    _seed_service_territories(session, orgs)
    return orgs


def _upsert_org(
    session: Session,
    *,
    legal_name: str,
    kind: str,
    organization_type: str,
    energy_type: str,
    website: str | None = None,
    regulatory_status: str = "unknown",
    current_status: str = "ACTIVE",
    successor_id=None,
) -> Organization:
    canonical = organization_canonical_id(kind, legal_name)
    row = session.scalar(select(Organization).where(Organization.canonical_id == canonical))
    if row is None:
        row = session.scalar(select(Organization).where(Organization.legal_name == legal_name))
    if row is None:
        row = Organization(
            canonical_id=canonical,
            slug=slugify_org(legal_name),
            legal_name=legal_name,
            operating_name=legal_name,
            display_name=legal_name,
            organization_type=organization_type,
            energy_type=energy_type,
            regulatory_status=regulatory_status,
            website=website,
            current_status=current_status,
            successor_organization_id=successor_id,
        )
        session.add(row)
        session.flush()
    else:
        row.display_name = legal_name
        row.organization_type = organization_type
        row.energy_type = energy_type
        row.regulatory_status = regulatory_status
        row.current_status = current_status
        if successor_id:
            row.successor_organization_id = successor_id
        if website:
            row.website = website
    return row


def _ensure_alias(session: Session, org: Organization, alias: str, alias_type: str, publisher: str, dataset: str | None) -> None:
    existing = session.scalar(
        select(OrganizationAlias).where(
            OrganizationAlias.organization_id == org.id,
            OrganizationAlias.alias == alias,
            OrganizationAlias.alias_type == alias_type,
        )
    )
    if existing is None:
        session.add(
            OrganizationAlias(
                organization_id=org.id,
                alias=alias,
                alias_type=alias_type,
                source_publisher=publisher,
                source_dataset=dataset,
                confidence="high",
                status="active",
            )
        )


def _ensure_relationship(session: Session, source: Organization, target: Organization, rel_type: str, year: str) -> None:
    existing = session.scalar(
        select(OrganizationRelationship).where(
            OrganizationRelationship.from_organization_id == source.id,
            OrganizationRelationship.to_organization_id == target.id,
            OrganizationRelationship.relationship_type == rel_type,
        )
    )
    if existing is None:
        session.add(
            OrganizationRelationship(
                from_organization_id=source.id,
                to_organization_id=target.id,
                relationship_type=rel_type,
                effective_from=year,
                source_publisher="oeb",
                notes="Governed public merger/successor mapping. Historical rows keep the predecessor name.",
                status="active",
            )
        )


def _seed_rate_classes(session: Session) -> None:
    for spec in GENERIC_RATE_CLASSES:
        canonical_id = f"bhalo:rate-class:on:electricity:{slugify_org(spec['canonical_name'])}"
        row = session.scalar(select(RateClass).where(RateClass.canonical_id == canonical_id))
        payload = {
            "canonical_name": spec["canonical_name"],
            "display_name": spec["display_name"],
            "energy_type": "electricity",
            "customer_segment": spec["customer_segment"],
            "demand_threshold": spec["demand_threshold"],
            "unit_context": spec["unit_context"],
            "source_definition": spec["source_definition"],
            "confidentiality_omission": True,
            "status": "active",
        }
        if row is None:
            session.add(RateClass(canonical_id=canonical_id, **payload))
        else:
            for key, value in payload.items():
                setattr(row, key, value)


def _seed_service_territories(session: Session, orgs: dict[str, Organization]) -> None:
    ontario = session.scalar(select(Geography).where(Geography.slug == "ontario"))
    gis = session.scalar(
        select(SourceDataset).where(SourceDataset.identity_key == "oeb:opendata:electricity-and-natural-gas-distributors-service-areas-mapping-data")
    )
    existing = session.scalar(
        select(ServiceTerritory).where(ServiceTerritory.name == "Ontario electricity distributor service areas")
    )
    if existing is None:
        session.add(
            ServiceTerritory(
                organization_id=None,
                name="Ontario electricity distributor service areas",
                energy_type="electricity",
                geography_id=ontario.id if ontario else None,
                source_dataset_id=gis.id if gis else None,
                source_version="open-data-electricity-map-20260629",
                geometry_version="20260629",
                geometry_available=True,
                notes=(
                    "OEB publishes current GIS polygons. Historical territory versions are not reconstructed "
                    "in Increment 04. Municipality / CSD / FSA overlays remain future work."
                ),
                status="current",
            )
        )
        session.add(
            ServiceTerritory(
                organization_id=None,
                name="Ontario natural gas distributor service areas",
                energy_type="natural_gas",
                geography_id=ontario.id if ontario else None,
                source_dataset_id=gis.id if gis else None,
                source_version="open-data-naturalgas-map-20260225",
                geometry_version="20260225",
                geometry_available=True,
                notes="Current GIS only. Per-distributor polygon attach is future work.",
                status="current",
            )
        )
    hydro_one = orgs.get("Hydro One Networks Inc.")
    if hydro_one and session.scalar(select(ServiceTerritory).where(ServiceTerritory.organization_id == hydro_one.id)) is None:
        session.add(
            ServiceTerritory(
                organization_id=hydro_one.id,
                name="Hydro One Networks licensed service area",
                energy_type="electricity",
                geography_id=ontario.id if ontario else None,
                source_dataset_id=gis.id if gis else None,
                geometry_available=False,
                notes="Placeholder organization→territory link. Licensed km² comes from RRR 2.1.5.5 once ingested.",
                status="current",
            )
        )
