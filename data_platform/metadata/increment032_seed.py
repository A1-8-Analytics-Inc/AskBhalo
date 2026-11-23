"""Increment 03.2 seed: contracts, 30 products, formulas, settlement, prohibited, backlog."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.governance.classifications import DERIVED, IESO_EQUATION, MODELLED, PUBLISHED, validate_metric_spec
from data_platform.metadata.increment03_seed import _upsert_metric
from data_platform.metadata.increment032.contracts import CANONICAL_PRODUCTS
from data_platform.metadata.increment032.governance import (
    CROSSWALK,
    FORMULAS,
    FUEL_APPLICABILITY,
    INTERTIE_SIGN,
    NEW_METRICS,
    PROHIBITED,
    SETTLEMENT_EQUATIONS,
    backlog_items,
)
from data_platform.metadata.increment032.products import CONSUMER_PRODUCTS, FAMILY
from data_platform.models.canonical import (
    CanonicalField,
    CanonicalPhysicalAsset,
    CanonicalProduct,
    ConsumerProduct,
    FuelMetricApplicability,
    ImplementationBacklogItem,
    IntertieSignConvention,
    MetricFormula,
    MetricSettlementCrosswalk,
    ProhibitedCalculation,
    SettlementEquation,
    SourceFieldMapping,
)
from data_platform.models.catalog import Metric, ProductDomain, ProductFamily, ProductFamilyMember
from data_platform.models.forecast import MetricComparability
from data_platform.models.semantic import SemanticEdge
from data_platform.models.source import SourceDataset

OWNER = "Ask Bhalo Data Products"


def seed_increment_032(session: Session) -> None:
    _classify_existing_metrics(session)
    _deprecate_total_load_ontario_demand_error(session)
    _seed_family(session)
    _seed_canonical(session)
    _seed_new_metrics(session)
    _seed_formulas(session)
    _seed_settlement(session)
    _seed_prohibited(session)
    _seed_applicability(session)
    _seed_consumer_products(session)
    _seed_backlog(session)
    session.flush()


def _classify_existing_metrics(session: Session) -> None:
    published = {
        "ontario_electricity_demand": "all Ontario demand",
        "market_demand": "IESO-administered market demand including exports",
        "ieso_day_ahead_total_load": "Totals-report Total Load (not Ontario Demand)",
        "ieso_predispatch_total_load": "Totals-report Total Load (not Ontario Demand)",
        "ieso_realtime_total_load": "Totals-report Total Load (not Ontario Demand)",
        "ieso_realtime_ontario_demand": "all Ontario demand",
        "fsa_electricity_consumption": "FSA residential + GS <50kW",
        "industrial_load_by_sector": "reported IESO industrial sectors",
    }
    for slug, population in published.items():
        row = session.scalar(select(Metric).where(Metric.slug == slug))
        if row is None:
            continue
        row.classification = PUBLISHED
        row.ieso_published = True
        row.methodology_owner = "IESO"
        row.formula = None
        row.formula_version = None
        row.reproducibility_status = "PUBLICLY_REPRODUCIBLE"
        row.population_scope = population
        row.lifecycle_status = "ACTIVE"
        row.claim_type = "DESCRIPTIVE"
    for slug in (
        "forecast_error_mw",
        "day_ahead_forecast_error_mw",
        "day_ahead_forecast_error_pct",
        "predispatch_forecast_error_mw",
        "predispatch_forecast_error_pct",
    ):
        row = session.scalar(select(Metric).where(Metric.slug == slug))
        if row is None:
            continue
        row.classification = DERIVED
        row.lifecycle_status = "DEPRECATED"
        row.certification_status = "draft"
        row.methodology_owner = "Ask Bhalo"
        row.known_limitations = (
            (row.known_limitations or "")
            + " DEPRECATED: Total Load versus Ontario Demand is not Ontario Demand forecast error."
        )


def _deprecate_total_load_ontario_demand_error(session: Session) -> None:
    da = session.scalar(select(Metric).where(Metric.slug == "ieso_day_ahead_total_load"))
    pd = session.scalar(select(Metric).where(Metric.slug == "ieso_predispatch_total_load"))
    actual = session.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
    if da and actual:
        row = session.scalar(
            select(MetricComparability).where(
                MetricComparability.forecast_metric_id == da.id,
                MetricComparability.actual_metric_id == actual.id,
            )
        )
        if row is not None:
            row.rationale = (
                "DEPRECATED as Ontario Demand forecast error. Total Load remains a system-load measure "
                "and is not Adequacy Ontario Demand. Comparability stays non-exact so error cannot publish."
            )
    if pd and actual:
        row = session.scalar(
            select(MetricComparability).where(
                MetricComparability.forecast_metric_id == pd.id,
                MetricComparability.actual_metric_id == actual.id,
            )
        )
        if row is not None:
            row.rationale = (
                "DEPRECATED as Ontario Demand forecast error. Use Adequacy Average/Peak/Forecast Ontario Demand."
            )
    for edge in session.scalars(
        select(SemanticEdge).where(
            SemanticEdge.relationship_type.in_(("FORECASTS", "COMPARED_WITH")),
            SemanticEdge.source_entity_id.in_(
                ("ieso_day_ahead_total_load", "ieso_predispatch_total_load")
            ),
            SemanticEdge.target_entity_id == "ontario_electricity_demand",
        )
    ).all():
        edge.relationship_status = "deprecated"
        edge.extra = {**(edge.extra or {}), "reason": "total_load_not_ontario_demand_forecast"}


def _seed_family(session: Session) -> None:
    domain = session.scalar(select(ProductDomain).where(ProductDomain.slug == "energy-utilities"))
    if domain is None:
        domain = ProductDomain(slug="energy-utilities", name="Energy & Utilities", description="Ontario energy markets.")
        session.add(domain)
        session.flush()
    family = session.scalar(select(ProductFamily).where(ProductFamily.slug == FAMILY))
    if family is None:
        family = ProductFamily(
            slug=FAMILY,
            name="Ontario IESO Market Intelligence",
            description="Current-market IESO analytical products built on canonical contracts.",
            domain_id=domain.id,
        )
        session.add(family)
        session.flush()
    for product in CONSUMER_PRODUCTS:
        exists = session.scalar(
            select(ProductFamilyMember).where(
                ProductFamilyMember.family_id == family.id,
                ProductFamilyMember.planned_slug == product["product_id"],
            )
        )
        if exists is None:
            session.add(
                ProductFamilyMember(
                    family_id=family.id,
                    planned_slug=product["product_id"],
                    planned_name=product["name"],
                    member_status="potential",
                    description=product["description"],
                    notes=f"status={product['status']}; commercially visible; pipelines incomplete",
                )
            )


def _seed_canonical(session: Session) -> None:
    for spec in CANONICAL_PRODUCTS:
        row = session.scalar(select(CanonicalProduct).where(CanonicalProduct.slug == spec["slug"]))
        payload = {k: spec[k] for k in (
            "code", "slug", "name", "purpose", "grain", "native_grains",
            "business_key_notes", "vintage_strategy", "population_scope", "status", "contract_path",
        )}
        payload["commercial_exposed"] = False
        if row is None:
            row = CanonicalProduct(**payload)
            session.add(row)
            session.flush()
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        for asset in spec["assets"]:
            existing = session.scalar(
                select(CanonicalPhysicalAsset).where(
                    CanonicalPhysicalAsset.canonical_product_id == row.id,
                    CanonicalPhysicalAsset.slug == asset["slug"],
                )
            )
            if existing is None:
                session.add(CanonicalPhysicalAsset(canonical_product_id=row.id, **asset))
            else:
                for key, value in asset.items():
                    setattr(existing, key, value)
        for field in spec["fields"]:
            existing = session.scalar(
                select(CanonicalField).where(
                    CanonicalField.canonical_product_id == row.id,
                    CanonicalField.canonical_field == field["canonical_field"],
                )
            )
            allowed = {c.key for c in CanonicalField.__table__.columns} - {"id", "canonical_product_id", "created_at", "updated_at"}
            data = {k: v for k, v in field.items() if k in allowed}
            if existing is None:
                session.add(CanonicalField(canonical_product_id=row.id, **data))
            else:
                for key, value in data.items():
                    setattr(existing, key, value)
        for mapping in spec.get("mappings", []):
            identity = mapping["source_dataset_identity"]
            existing = session.scalar(
                select(SourceFieldMapping).where(
                    SourceFieldMapping.canonical_product == spec["slug"],
                    SourceFieldMapping.canonical_field == mapping["canonical_field"],
                    SourceFieldMapping.source_dataset_identity == identity,
                )
            )
            dataset = _dataset_by_identity(session, identity)
            payload = dict(
                publisher="ieso",
                source_dataset_id=dataset.id if dataset else None,
                source_dataset_identity=identity,
                source_field_name=mapping.get("source_field_name"),
                source_field_path=mapping.get("source_field_path"),
                canonical_product=spec["slug"],
                canonical_field=mapping["canonical_field"],
                verification_status=mapping["verification_status"],
                verified_from=mapping.get("verified_from"),
                notes=mapping.get("notes"),
            )
            if payload["verification_status"] == "VERIFIED" and not payload["source_field_name"]:
                payload["verification_status"] = "UNVERIFIED"
            if existing is None:
                session.add(SourceFieldMapping(**payload))
            else:
                for key, value in payload.items():
                    setattr(existing, key, value)


def _dataset_by_identity(session: Session, identity: str) -> SourceDataset | None:
    row = session.scalar(select(SourceDataset).where(SourceDataset.identity_key == identity))
    if row:
        return row
    needle = identity.split(":")[-1].replace("-", " ")
    for candidate in session.scalars(select(SourceDataset)).all():
        blob = f"{candidate.identity_key} {candidate.slug} {candidate.name}".lower()
        if needle.lower() in blob:
            return candidate
    return None


def _seed_new_metrics(session: Session) -> None:
    for spec in NEW_METRICS:
        if spec["classification"] == MODELLED:
            continue
        validate_metric_spec(spec)
        _upsert_metric(session, spec)
    modelled = session.scalars(select(Metric).where(Metric.classification == MODELLED)).all()
    for row in modelled:
        if row.certification_status in {"validated", "certified", "published"}:
            row.certification_status = "draft"
            row.lifecycle_status = "BLOCKED"


def _seed_formulas(session: Session) -> None:
    allowed = {c.key for c in MetricFormula.__table__.columns} - {"id", "created_at", "updated_at"}
    for spec in FORMULAS:
        data = {k: v for k, v in spec.items() if k in allowed}
        row = session.scalar(
            select(MetricFormula).where(
                MetricFormula.metric_slug == data["metric_slug"],
                MetricFormula.formula_version == data["formula_version"],
            )
        )
        if row is None:
            session.add(MetricFormula(**data))
        else:
            for key, value in data.items():
                setattr(row, key, value)


def _seed_settlement(session: Session) -> None:
    for spec in SETTLEMENT_EQUATIONS:
        row = session.scalar(select(SettlementEquation).where(SettlementEquation.equation_id == spec["equation_id"]))
        if row is None:
            session.add(SettlementEquation(**spec))
        else:
            for key, value in spec.items():
                setattr(row, key, value)
    for spec in CROSSWALK:
        row = session.scalar(
            select(MetricSettlementCrosswalk).where(
                MetricSettlementCrosswalk.metric_slug == spec["metric_slug"],
                MetricSettlementCrosswalk.charge_type == spec["charge_type"],
            )
        )
        if spec["equation_classification"] == IESO_EQUATION and spec.get("missing_public_inputs"):
            spec["settlement_claim_allowed"] = False
        if row is None:
            session.add(MetricSettlementCrosswalk(**spec))
        else:
            for key, value in spec.items():
                setattr(row, key, value)


def _seed_prohibited(session: Session) -> None:
    for spec in PROHIBITED:
        row = session.scalar(select(ProhibitedCalculation).where(ProhibitedCalculation.key == spec["key"]))
        if row is None:
            session.add(ProhibitedCalculation(**spec))
        else:
            for key, value in spec.items():
                setattr(row, key, value)


def _seed_applicability(session: Session) -> None:
    for fuel, family, applicable, policy in FUEL_APPLICABILITY:
        row = session.scalar(
            select(FuelMetricApplicability).where(
                FuelMetricApplicability.fuel_type == fuel,
                FuelMetricApplicability.metric_family == family,
            )
        )
        if row is None:
            session.add(
                FuelMetricApplicability(
                    fuel_type=fuel, metric_family=family, applicable=applicable, null_policy=policy
                )
            )
        else:
            row.applicable = applicable
            row.null_policy = policy
    sign = session.scalar(select(IntertieSignConvention).where(IntertieSignConvention.source_dataset == INTERTIE_SIGN["source_dataset"]))
    if sign is None:
        session.add(IntertieSignConvention(**INTERTIE_SIGN))
    elif sign.verification_status != "VERIFIED":
        for key, value in INTERTIE_SIGN.items():
            setattr(sign, key, value)


def _seed_consumer_products(session: Session) -> None:
    protected = {
        "lifecycle",
        "delivery_status",
        "data_available",
        "api_available",
        "download_available",
        "status",
        "quality_status",
        "history",
        "freshness",
        "existing_coverage",
        "missing_sources",
        "known_limitations",
    }
    for spec in CONSUMER_PRODUCTS:
        row = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == spec["product_id"]))
        if row is None:
            session.add(ConsumerProduct(**spec))
        else:
            preserve = row.lifecycle in {"BETA", "LIVE"}
            for key, value in spec.items():
                if preserve and key in protected:
                    continue
                setattr(row, key, value)


def _seed_backlog(session: Session) -> None:
    for spec in backlog_items():
        row = session.scalar(select(ImplementationBacklogItem).where(ImplementationBacklogItem.backlog_id == spec["backlog_id"]))
        if row is None:
            session.add(ImplementationBacklogItem(**spec))
        else:
            for key, value in spec.items():
                setattr(row, key, value)
