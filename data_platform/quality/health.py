"""Layered health: source, pipeline, dataset, metric, product.

Product health is operational trust for the *current published contract*.
It is not product coverage and not product maturity.

Only ACTIVE dependencies with required_for_current_release=true may affect
product health. PLANNED assets and planned PRIMARY sources never degrade it.
EXPECTED_PARTIAL does not degrade product health.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.models.catalog import DataProduct, DataProductMetric, DataProductSource, Metric
from data_platform.models.quality import CompletenessAssessment, HealthAssessment
from data_platform.models.semantic import CoverageMatrixRow, CuratedAsset
from data_platform.models.source import SourceDataset, SourceIngestion
from data_platform.quality.completeness import normalize_completeness_state
from data_platform.quality.product_semantics import (
    DependencyActivation,
    asset_participates_in_health,
    coverage_from_assets,
    normalize_token,
)

HEALTH_RANK = {
    "failed": 50,
    "stale": 40,
    "degraded": 30,
    "unknown": 10,
    "healthy": 0,
}


def _worse(left: str, right: str) -> str:
    return left if HEALTH_RANK.get(left, 0) >= HEALTH_RANK.get(right, 0) else right


def normalize_role(role: str | None) -> str:
    return (role or "UNKNOWN").upper()


def resolve_dependency_activation(link, dataset: SourceDataset | None) -> DependencyActivation:
    role = normalize_role(getattr(link, "role", None))
    lifecycle = getattr(link, "dependency_lifecycle", None)
    required = getattr(link, "required_for_current_release", None)
    kind = getattr(link, "relationship_kind", None)
    notes = getattr(link, "notes", None)
    status = (getattr(dataset, "productization_status", None) or "").lower() if dataset else ""
    slug = getattr(dataset, "slug", "") if dataset else ""

    if lifecycle is None:
        if slug == "hourly_ontario_market_demand":
            lifecycle = "ACTIVE"
        else:
            lifecycle = "PLANNED"
    lifecycle = normalize_token(lifecycle, "PLANNED")

    if required is None:
        required = slug == "hourly_ontario_market_demand" and lifecycle == "ACTIVE"

    if kind is None:
        kind = "RELATED" if role in {"OPTIONAL"} and lifecycle == "PLANNED" else "DEPENDENCY"
    kind = normalize_token(kind, "DEPENDENCY")

    participates = lifecycle == "ACTIVE" and bool(required) and kind != "RELATED"
    criticality = "supporting"
    if not participates:
        if lifecycle != "ACTIVE":
            criticality = "planned"
        elif kind == "RELATED":
            criticality = "related"
        else:
            criticality = "inactive"
    elif role == "PRIMARY":
        criticality = "critical"
    elif role == "HISTORICAL" and status in {"productized", "governed", "standardized", "ingesting"}:
        criticality = "critical"
    elif role == "HISTORICAL":
        criticality = "historical"
    elif role == "VALIDATION":
        criticality = "validation"
    elif role == "REFERENCE":
        criticality = "reference"
    elif role == "SUPPORTING":
        # Productizing a supporting source must not promote it to critical.
        criticality = "supporting"
    elif status == "productized":
        criticality = "critical"
    else:
        criticality = "supporting"

    return DependencyActivation(
        role=role,
        lifecycle=lifecycle,
        required_for_current_release=bool(required),
        relationship_kind=kind,
        participates_in_health=participates,
        criticality=criticality,
        notes=notes,
    )


def operational_criticality(
    role: str | None,
    productization_status: str | None,
    *,
    lifecycle: str | None = "ACTIVE",
    required_for_current_release: bool = True,
    relationship_kind: str | None = "DEPENDENCY",
) -> str:
    class _Link:
        pass

    class _Dataset:
        pass

    link = _Link()
    link.role = role
    link.dependency_lifecycle = lifecycle
    link.required_for_current_release = required_for_current_release
    link.relationship_kind = relationship_kind
    link.notes = None
    dataset = _Dataset()
    dataset.productization_status = productization_status
    dataset.slug = "hourly_ontario_market_demand" if (role or "").upper() == "HISTORICAL" and (productization_status or "").lower() == "productized" else ""
    return resolve_dependency_activation(link, dataset).criticality


def completeness_to_dataset_health(completeness_state: str | None) -> str:
    state = normalize_completeness_state(completeness_state)
    if state in {None, "UNKNOWN"}:
        return "unknown"
    if state in {"COMPLETE", "EXPECTED_PARTIAL"}:
        return "healthy"
    if state == "MISSING":
        return "degraded"
    if state == "SOURCE_LAG":
        return "degraded"
    if state == "PROCESSING_LAG":
        return "stale"
    return "unknown"


def pipeline_health_from_ingestion(ingestion: SourceIngestion | None) -> str:
    if ingestion is None:
        return "unknown"
    if ingestion.status in {"succeeded", "succeeded_duplicate", "completed", "skipped_duplicate"}:
        return "healthy"
    if ingestion.status == "quality_failed":
        return "failed"
    if ingestion.status in {"failed", "source_invalid"}:
        return "failed"
    if ingestion.status == "started":
        return "unknown"
    return "degraded"


def source_health_from_access(*, accessible: bool, last_seen_at, last_ingestion: SourceIngestion | None) -> str:
    if not accessible:
        return "failed"
    return pipeline_health_from_ingestion(last_ingestion) if last_ingestion else "unknown"


@dataclass
class LayeredHealth:
    source_health: str = "unknown"
    pipeline_health: str = "unknown"
    dataset_health: str = "unknown"
    metric_health: str = "unknown"
    product_health: str = "unknown"
    product_maturity: str | None = None
    product_coverage: str | None = None
    completeness_state: str | None = None
    freshness_state: str | None = None
    quality_origin: str = "UNKNOWN"
    composition_status: str | None = None
    last_successful_refresh: str | None = None
    source_issues: list[dict] = field(default_factory=list)
    bhalo_issues: list[dict] = field(default_factory=list)
    active_dependencies: list[dict] = field(default_factory=list)
    planned_dependencies: list[dict] = field(default_factory=list)
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "source_health": self.source_health,
            "pipeline_health": self.pipeline_health,
            "dataset_health": self.dataset_health,
            "metric_health": self.metric_health,
            "product_health": self.product_health,
            "product_maturity": self.product_maturity,
            "product_coverage": self.product_coverage,
            "completeness_state": self.completeness_state,
            "freshness_state": self.freshness_state,
            "quality_origin": self.quality_origin,
            "composition_status": self.composition_status,
            "last_successful_refresh": self.last_successful_refresh,
            "source_issues": self.source_issues,
            "bhalo_issues": self.bhalo_issues,
            "active_dependencies": self.active_dependencies,
            "planned_dependencies": self.planned_dependencies,
            "details": self.details,
        }


def compose_product_health(
    *,
    operational: str,
    expected_partial_only: bool = False,
    **_ignored,
) -> str:
    """Operational health of the current published contract.

    Planned/unpublished assets and EXPECTED_PARTIAL never yield a degraded product.
    Coverage is a separate field and is not returned here.
    """
    if operational == "failed":
        return "failed"
    if operational == "stale":
        return "stale"
    if operational == "degraded":
        return "degraded"
    if expected_partial_only:
        return "healthy"
    if operational == "healthy":
        return "healthy"
    return operational if operational in HEALTH_RANK else "unknown"


def apply_role_impact(operational: str, criticality: str) -> str:
    if criticality == "critical":
        return operational
    if criticality in {"supporting", "optional", "reference", "historical", "validation", "planned", "inactive", "related"}:
        if operational == "failed":
            return "degraded" if criticality == "validation" else "healthy"
        return "healthy"
    return "healthy"


def assess_product(session: Session, product: DataProduct) -> LayeredHealth:
    assets = session.scalars(select(CuratedAsset).where(CuratedAsset.data_product_id == product.id)).all()
    links = session.scalars(
        select(DataProductSource).where(DataProductSource.data_product_id == product.id)
    ).all()
    active_assets = [a for a in assets if asset_participates_in_health(a)]
    planned_assets = [a for a in assets if not asset_participates_in_health(a)]
    coverage = coverage_from_assets(assets)
    if getattr(product, "product_coverage", None) != coverage:
        product.product_coverage = coverage

    source_issues: list[dict] = []
    bhalo_issues: list[dict] = []
    operational = "unknown"
    completeness_state = None
    freshness_state = None
    origins: set[str] = set()
    source_health = "unknown"
    pipeline_health = "unknown"
    dataset_health = "unknown"
    active_dependencies: list[dict] = []
    planned_dependencies: list[dict] = []

    for link in links:
        dataset = session.get(SourceDataset, link.source_dataset_id)
        if dataset is None:
            continue
        activation = resolve_dependency_activation(link, dataset)
        dep_row = {
            "dataset_slug": dataset.slug,
            "dataset_name": dataset.name,
            "role": activation.role,
            "dependency_lifecycle": activation.lifecycle,
            "required_for_current_release": activation.required_for_current_release,
            "relationship_kind": activation.relationship_kind,
            "criticality": activation.criticality,
            "source_health": getattr(dataset, "source_health", None) or "unknown",
            "notes": activation.notes,
        }
        if activation.lifecycle == "ACTIVE" and activation.required_for_current_release:
            active_dependencies.append(dep_row)
        else:
            planned_dependencies.append(dep_row)

        last_ing = session.scalar(
            select(SourceIngestion)
            .where(SourceIngestion.source_dataset_id == dataset.id)
            .order_by(SourceIngestion.started_at.desc())
            .limit(1)
        )
        assessment = session.scalar(
            select(CompletenessAssessment)
            .where(CompletenessAssessment.source_dataset_id == dataset.id)
            .order_by(CompletenessAssessment.assessed_at.desc())
            .limit(1)
        )
        ds_health = getattr(dataset, "source_health", None) or "unknown"
        local_dataset_health = completeness_to_dataset_health(
            assessment.completeness_state if assessment else None
        )
        local_pipeline = pipeline_health_from_ingestion(last_ing)
        local_source = ds_health if ds_health != "unknown" else local_pipeline
        combined = _worse(local_dataset_health, local_pipeline)
        if local_pipeline == "failed" and (last_ing is None or last_ing.status != "quality_failed"):
            combined = "failed"
        if assessment:
            cstate = normalize_completeness_state(assessment.completeness_state)
            if cstate == "EXPECTED_PARTIAL":
                local_dataset_health = "healthy"
                combined = local_pipeline if local_pipeline not in {"healthy", "unknown"} else "healthy"
                completeness_state = completeness_state or "EXPECTED_PARTIAL"
            else:
                completeness_state = cstate
                origins.add(assessment.quality_origin or "UNKNOWN")
            if assessment.timeliness_state:
                freshness_state = normalize_completeness_state(assessment.timeliness_state)

        if not activation.participates_in_health:
            continue

        impacted = apply_role_impact(combined, activation.criticality)
        operational = _worse(operational if operational != "unknown" else impacted, impacted)
        if activation.criticality == "critical":
            source_health = _worse(source_health if source_health != "unknown" else combined, local_source)
            pipeline_health = _worse(pipeline_health if pipeline_health != "unknown" else local_pipeline, local_pipeline)
            dataset_health = _worse(
                dataset_health if dataset_health != "unknown" else local_dataset_health,
                local_dataset_health,
            )
        if combined in {"failed", "degraded", "stale"}:
            issue = {
                "dataset_slug": dataset.slug,
                "role": activation.role,
                "dependency_lifecycle": activation.lifecycle,
                "criticality": activation.criticality,
                "health": combined,
                "impact": "affects_product" if activation.criticality == "critical" else "does_not_fail_product",
            }
            origin = assessment.quality_origin if assessment else None
            if last_ing and last_ing.status in {"failed", "source_invalid"} and (
                getattr(last_ing, "quality_origin", None) or "BHALO"
            ) == "BHALO":
                bhalo_issues.append(issue)
            elif origin == "SOURCE":
                source_issues.append(issue)
            else:
                bhalo_issues.append(issue)

    for asset in active_assets:
        asset_health = asset.health_status or "unknown"
        if asset_health == "failed":
            operational = _worse(operational if operational != "unknown" else "failed", "failed")
            dataset_health = _worse(dataset_health, "failed")
            bhalo_issues.append({"asset_slug": asset.slug, "health": "failed", "impact": "affects_product"})
        elif asset_health in {"degraded", "stale"}:
            operational = _worse(operational if operational != "unknown" else asset_health, asset_health)
            dataset_health = _worse(dataset_health, asset_health)

    if operational == "unknown" and active_assets:
        if any((a.health_status or "unknown") == "healthy" for a in active_assets):
            operational = "healthy"

    expected_partial_only = completeness_state == "EXPECTED_PARTIAL" and operational in {"healthy", "unknown"}
    product_health = compose_product_health(
        operational=operational,
        expected_partial_only=expected_partial_only,
    )

    metric_health = "healthy" if product_health == "healthy" else product_health

    origin = "UNKNOWN"
    if origins == {"SOURCE"}:
        origin = "SOURCE"
    elif origins == {"BHALO"}:
        origin = "BHALO"
    elif origins:
        origin = "MIXED"

    latest = None
    for dep in active_dependencies:
        ds = session.scalar(select(SourceDataset).where(SourceDataset.slug == dep["dataset_slug"]))
        if ds is None:
            continue
        cand = session.scalar(
            select(SourceIngestion)
            .where(SourceIngestion.source_dataset_id == ds.id)
            .order_by(SourceIngestion.started_at.desc())
            .limit(1)
        )
        if cand and (latest is None or cand.started_at > latest.started_at):
            latest = cand
    last_refresh = None
    if latest and latest.completed_at and latest.status in {"succeeded", "succeeded_duplicate"}:
        last_refresh = latest.completed_at.isoformat()
        if pipeline_health == "unknown":
            pipeline_health = pipeline_health_from_ingestion(latest)

    return LayeredHealth(
        source_health=source_health if source_health != "unknown" else pipeline_health,
        pipeline_health=pipeline_health,
        dataset_health=dataset_health if dataset_health != "unknown" else completeness_to_dataset_health(completeness_state),
        metric_health=metric_health,
        product_health=product_health,
        product_maturity=getattr(product, "product_maturity", None),
        product_coverage=coverage,
        completeness_state=completeness_state,
        freshness_state=freshness_state,
        quality_origin=origin,
        composition_status=product.composition_status,
        last_successful_refresh=last_refresh,
        source_issues=source_issues,
        bhalo_issues=bhalo_issues,
        active_dependencies=active_dependencies,
        planned_dependencies=planned_dependencies,
        details={
            "active_contract_assets": len(active_assets),
            "planned_assets": len(planned_assets),
            "source_links": len(links),
            "current_release_scope": getattr(product, "current_release_scope", None),
        },
    )


def assess_metric(session: Session, metric: Metric) -> dict:
    product_ids = [
        row.data_product_id
        for row in session.scalars(select(DataProductMetric).where(DataProductMetric.metric_id == metric.id)).all()
    ]
    upstream = []
    worst = "healthy"
    source_health = "healthy"
    for row in session.scalars(select(CoverageMatrixRow).where(CoverageMatrixRow.metric_id == metric.id)).all():
        dataset = session.get(SourceDataset, row.source_dataset_id)
        if dataset is None:
            continue
        activation = resolve_dependency_activation(row, dataset)
        ds_health = getattr(dataset, "source_health", None) or "unknown"
        last_ing = session.scalar(
            select(SourceIngestion)
            .where(SourceIngestion.source_dataset_id == dataset.id)
            .order_by(SourceIngestion.started_at.desc())
            .limit(1)
        )
        pipeline = pipeline_health_from_ingestion(last_ing)
        combined = _worse(ds_health, pipeline)
        impacted = apply_role_impact(combined, activation.criticality) if activation.participates_in_health else "healthy"
        if activation.participates_in_health and activation.criticality == "critical":
            worst = _worse(worst, impacted)
            source_health = _worse(source_health, ds_health if ds_health != "unknown" else pipeline)
        trustworthy = True
        if activation.participates_in_health and activation.criticality == "critical" and impacted in {"failed", "stale"}:
            trustworthy = False
        upstream.append(
            {
                "dataset_slug": dataset.slug,
                "role": activation.role,
                "dependency_lifecycle": activation.lifecycle,
                "required_for_current_release": activation.required_for_current_release,
                "relationship_kind": activation.relationship_kind,
                "planned": activation.lifecycle != "ACTIVE",
                "criticality": activation.criticality,
                "source_health": ds_health,
                "pipeline_health": pipeline,
                "impact_on_metric": impacted,
                "trustworthy": trustworthy,
            }
        )

    product_healths = []
    product_versions = []
    for pid in product_ids:
        product = session.get(DataProduct, pid)
        if product:
            assessed = assess_product(session, product)
            product_healths.append(assessed.product_health)
            product_versions.append({"slug": product.slug, "version": product.version, "maturity": assessed.product_maturity})

    metric_health = worst
    if any(h == "failed" for h in product_healths) and worst == "failed":
        metric_health = "failed"
    completeness = None
    freshness = None
    assessment = None
    active_up = [row for row in upstream if not row["planned"] and row.get("required_for_current_release")]
    lookup_slug = (active_up[0] if active_up else upstream[0] if upstream else {}).get("dataset_slug")
    if lookup_slug:
        ds = session.scalar(select(SourceDataset).where(SourceDataset.slug == lookup_slug))
        if ds:
            assessment = session.scalar(
                select(CompletenessAssessment)
                .where(CompletenessAssessment.source_dataset_id == ds.id)
                .order_by(CompletenessAssessment.assessed_at.desc())
                .limit(1)
            )
    if assessment:
        completeness = normalize_completeness_state(assessment.completeness_state)
        freshness = normalize_completeness_state(assessment.timeliness_state)
        if completeness == "MISSING" and metric_health == "healthy":
            metric_health = "degraded"

    last_calc = metric.last_successful_calculation.isoformat() if getattr(metric, "last_successful_calculation", None) else None
    if last_calc is None:
        latest = session.scalar(select(SourceIngestion).order_by(SourceIngestion.completed_at.desc()).limit(1))
        if latest and latest.status in {"succeeded", "succeeded_duplicate"}:
            last_calc = latest.completed_at.isoformat() if latest.completed_at else None

    return {
        "metric_slug": metric.slug,
        "metric": metric.display_name,
        "certification_status": metric.certification_status,
        "metric_health": metric_health,
        "source_health": source_health,
        "trustworthy": metric_health in {"healthy", "degraded"} and metric.certification_status in {"validated", "certified"},
        "completeness_state": completeness,
        "freshness_state": freshness,
        "quality_status": metric.quality_status,
        "current_product_version": product_versions[0]["version"] if product_versions else metric.version,
        "last_successful_calculation": last_calc,
        "known_limitations": metric.known_limitations,
        "upstream": upstream,
        "active_source_dependencies": [row for row in upstream if not row["planned"]],
        "planned_source_dependencies": [row for row in upstream if row["planned"]],
        "data_products": product_healths,
        "product_versions": product_versions,
    }


def source_dependents(session: Session, dataset: SourceDataset) -> dict:
    products = []
    for link in session.scalars(
        select(DataProductSource).where(DataProductSource.source_dataset_id == dataset.id)
    ).all():
        product = session.get(DataProduct, link.data_product_id)
        if product is None:
            continue
        activation = resolve_dependency_activation(link, dataset)
        products.append(
            {
                "slug": product.slug,
                "name": product.name,
                "role": activation.role,
                "dependency_lifecycle": activation.lifecycle,
                "required_for_current_release": activation.required_for_current_release,
                "relationship_kind": activation.relationship_kind,
                "criticality": activation.criticality,
                "product_health": product.product_health,
                "product_maturity": getattr(product, "product_maturity", None),
                "product_coverage": getattr(product, "product_coverage", None),
            }
        )
    metrics = []
    for row in session.scalars(
        select(CoverageMatrixRow).where(CoverageMatrixRow.source_dataset_id == dataset.id)
    ).all():
        metric = session.get(Metric, row.metric_id) if row.metric_id else None
        if metric is None:
            continue
        activation = resolve_dependency_activation(row, dataset)
        metrics.append(
            {
                "slug": metric.slug,
                "display_name": metric.display_name,
                "role": activation.role,
                "dependency_lifecycle": activation.lifecycle,
                "required_for_current_release": activation.required_for_current_release,
                "relationship_kind": activation.relationship_kind,
                "criticality": activation.criticality,
                "planned": activation.lifecycle != "ACTIVE",
                "metric_health": getattr(metric, "metric_health", None) or metric.quality_status,
                "certification_status": metric.certification_status,
            }
        )
    assets = []
    for product_row in products:
        product = session.scalar(select(DataProduct).where(DataProduct.slug == product_row["slug"]))
        if product is None:
            continue
        for asset in session.scalars(select(CuratedAsset).where(CuratedAsset.data_product_id == product.id)).all():
            assets.append(
                {
                    "slug": asset.slug,
                    "name": asset.name,
                    "status": asset.status,
                    "lifecycle": getattr(asset, "lifecycle", None),
                    "in_current_contract": getattr(asset, "in_current_contract", None),
                    "health_status": asset.health_status,
                    "product_slug": product.slug,
                    "affects_product_health": asset_participates_in_health(asset),
                }
            )
    return {
        "dataset_slug": dataset.slug,
        "dataset_name": dataset.name,
        "dependent_curated_assets": assets,
        "dependent_metrics": metrics,
        "dependent_products": products,
    }


def persist_health_assessment(
    session: Session,
    *,
    entity_type: str,
    entity_id: str,
    health: LayeredHealth | dict,
    assessed_at,
) -> HealthAssessment:
    payload = health.to_dict() if isinstance(health, LayeredHealth) else health
    row = HealthAssessment(
        entity_type=entity_type,
        entity_id=entity_id,
        health_status=payload.get("product_health") or payload.get("metric_health") or payload.get("source_health") or "unknown",
        source_health=payload.get("source_health"),
        pipeline_health=payload.get("pipeline_health"),
        dataset_health=payload.get("dataset_health"),
        metric_health=payload.get("metric_health"),
        completeness_state=payload.get("completeness_state"),
        freshness_state=payload.get("freshness_state"),
        quality_origin=payload.get("quality_origin") or "UNKNOWN",
        details=payload,
        assessed_at=assessed_at,
    )
    session.add(row)
    return row
