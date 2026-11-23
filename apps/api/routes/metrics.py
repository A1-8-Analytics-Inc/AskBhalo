from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.models.catalog import DataProduct, DataProductMetric, Metric
from data_platform.models.semantic import (
    CanonicalDataElement,
    CoverageMatrixRow,
    DataElement,
    FieldElementMap,
    GlossaryTerm,
    SemanticEdge,
)
from data_platform.models.source import Publisher, SourceDataset, SourceIngestion
from data_platform.models.quality import QualityRuleResult
from data_platform.quality.health import assess_metric

router = APIRouter(prefix="/metrics", tags=["Metrics Governance"])


def _metric_or_404(db: Session, slug: str) -> Metric:
    row = db.scalar(select(Metric).where(Metric.slug == slug))
    if row is None:
        raise HTTPException(status_code=404, detail=f"Metric not found: {slug}")
    return row


def _products(db: Session, metric_id) -> list[dict]:
    rows = db.execute(
        select(DataProduct.slug, DataProduct.name)
        .join(DataProductMetric, DataProductMetric.data_product_id == DataProduct.id)
        .where(DataProductMetric.metric_id == metric_id)
    ).all()
    return [{"slug": slug, "name": name} for slug, name in rows]


def _sources(db: Session, metric_id) -> list[dict]:
    rows = db.execute(
        select(
            SourceDataset.slug,
            SourceDataset.name,
            Publisher.name,
            CoverageMatrixRow.role,
            CoverageMatrixRow.dependency_lifecycle,
            CoverageMatrixRow.required_for_current_release,
            CoverageMatrixRow.relationship_kind,
        )
        .join(CoverageMatrixRow, CoverageMatrixRow.source_dataset_id == SourceDataset.id)
        .join(Publisher, Publisher.id == SourceDataset.publisher_id)
        .where(CoverageMatrixRow.metric_id == metric_id)
    ).all()
    return [
        {
            "dataset_slug": slug,
            "dataset_name": name,
            "publisher": publisher,
            "role": role,
            "dependency_lifecycle": lifecycle,
            "required_for_current_release": required,
            "relationship_kind": kind,
            "planned": (lifecycle or "PLANNED") != "ACTIVE",
        }
        for slug, name, publisher, role, lifecycle, required, kind in rows
    ]


def _fields(db: Session, metric: Metric) -> list[dict]:
    edges = db.scalars(
        select(SemanticEdge).where(
            SemanticEdge.relationship_type.in_(["METRIC_DERIVED_FROM_FIELD", "FIELD_SUPPORTS_METRIC"]),
            or_(
                SemanticEdge.source_entity_id == metric.slug,
                SemanticEdge.target_entity_id == metric.slug,
            ),
        )
    ).all()
    names = set()
    for edge in edges:
        if edge.source_entity_type == "SourceField":
            names.add(edge.source_entity_id)
        if edge.target_entity_type == "SourceField":
            names.add(edge.target_entity_id)
    rows = db.scalars(select(DataElement).where(DataElement.canonical_field_name.in_(names))).all() if names else []
    return [
        {
            "source_field_name": row.source_field_name,
            "canonical_field_name": row.canonical_field_name,
            "unit": row.unit,
            "source_definition": row.source_definition,
        }
        for row in rows
    ]


def _canonical_elements(db: Session, metric: Metric) -> list[dict]:
    field_names = {row["canonical_field_name"] for row in _fields(db, metric)}
    if not field_names:
        return []
    elements = db.scalars(select(DataElement).where(DataElement.canonical_field_name.in_(field_names))).all()
    out = []
    for element in elements:
        mapping = db.scalar(select(FieldElementMap).where(FieldElementMap.data_element_id == element.id))
        if mapping is None:
            continue
        canonical = db.get(CanonicalDataElement, mapping.canonical_element_id)
        if canonical:
            out.append({"slug": canonical.slug, "display_name": canonical.display_name, "unit": canonical.unit})
    return out


def _glossary(db: Session, metric: Metric) -> list[dict]:
    edges = db.scalars(
        select(SemanticEdge).where(
            SemanticEdge.target_entity_type == "GlossaryTerm",
            or_(SemanticEdge.source_entity_id == metric.slug, SemanticEdge.target_entity_id == metric.slug),
        )
    ).all()
    slugs = {edge.target_entity_id if edge.target_entity_type == "GlossaryTerm" else edge.source_entity_id for edge in edges}
    if metric.slug in {"ontario_electricity_demand", "daily_peak_demand", "daily_average_demand", "daily_minimum_demand"}:
        slugs.add("ontario_demand")
    if metric.slug == "market_demand":
        slugs.add("market_demand")
    rows = db.scalars(select(GlossaryTerm).where(GlossaryTerm.slug.in_(slugs))).all() if slugs else []
    return [{"slug": row.slug, "term": row.term, "definition": row.canonical_definition} for row in rows]


def _related_metrics(db: Session, slug: str) -> list[dict]:
    edges = db.scalars(
        select(SemanticEdge).where(
            SemanticEdge.relationship_type.in_(
                ["METRIC_RELATED_TO_METRIC", "METRIC_DERIVED_FROM_METRIC"]
            ),
            or_(SemanticEdge.source_entity_id == slug, SemanticEdge.target_entity_id == slug),
        )
    ).all()
    out = []
    for edge in edges:
        other = edge.target_entity_id if edge.source_entity_id == slug else edge.source_entity_id
        metric = db.scalar(select(Metric).where(Metric.slug == other))
        if metric:
            out.append(
                {
                    "slug": metric.slug,
                    "display_name": metric.display_name,
                    "relationship_type": edge.relationship_type,
                }
            )
    return out


def _quality_rules(db: Session, slug: str) -> list[dict]:
    edges = db.scalars(
        select(SemanticEdge).where(
            SemanticEdge.relationship_type == "QUALITY_RULE_VALIDATES_METRIC",
            SemanticEdge.target_entity_id == slug,
        )
    ).all()
    latest = db.scalar(select(SourceIngestion).order_by(SourceIngestion.started_at.desc()).limit(1))
    results = []
    if latest:
        rows = db.scalars(
            select(QualityRuleResult).where(
                QualityRuleResult.source_ingestion_id == latest.id,
                QualityRuleResult.rule_id.in_([edge.source_entity_id for edge in edges] or ["__none__"]),
            )
        ).all()
        results = [{"rule_id": row.rule_id, "result": row.result, "message": row.message} for row in rows]
    return {
        "linked_rule_ids": [edge.source_entity_id for edge in edges],
        "latest_results": results,
    }


def _intelligence_row(db: Session, metric: Metric) -> dict:
    sources = _sources(db, metric.id)
    publisher = (
        sources[0]["publisher"]
        if sources
        else (
            "Ontario Energy Board"
            if getattr(metric, "publisher_slug", None) == "oeb"
            else "Independent Electricity System Operator"
        )
    )
    health = assess_metric(db, metric)
    payload = {
        "metric": metric.display_name,
        "metric_slug": metric.slug,
        "business_definition": metric.business_definition or metric.description,
        "technical_definition": metric.technical_definition or metric.source_definition,
        "unit": metric.unit_symbol or metric.unit,
        "time_grain": metric.time_grain or metric.frequency,
        "geographic_grain": metric.geographic_grain or "province",
        "source_publisher": publisher,
        "source_datasets": sources,
        "source_fields": _fields(db, metric),
        "canonical_data_elements": _canonical_elements(db, metric),
        "transformations": [
            edge.source_entity_id
            for edge in db.scalars(
                select(SemanticEdge).where(
                    SemanticEdge.relationship_type == "TRANSFORMATION_PRODUCES_METRIC",
                    SemanticEdge.target_entity_id == metric.slug,
                )
            )
        ],
        "formula": metric.formula or metric.methodology,
        "data_products": _products(db, metric.id),
        "api_endpoints": [metric.api_endpoint] if metric.api_endpoint else [],
        "quality_rules": _quality_rules(db, metric.slug),
        "glossary_terms": _glossary(db, metric),
        "related_metrics": _related_metrics(db, metric.slug),
        "metric_owner": metric.owner,
        "steward": metric.steward,
        "certification_status": metric.certification_status,
        "metric_health": health.get("metric_health") or metric.metric_health,
        "source_health": health.get("source_health"),
        "current_version": metric.version,
        "current_product_version": health.get("current_product_version") or metric.version,
        "freshness": health.get("freshness_state") or metric.quality_status,
        "completeness": health.get("completeness_state"),
        "quality_status": metric.quality_status,
        "last_successful_calculation": health.get("last_successful_calculation"),
        "lineage_status": "complete" if sources or metric.derived_metric else "declared",
        "known_limitations": metric.known_limitations,
        "calculation_type": metric.calculation_type,
        "aggregation_type": metric.aggregation_type or metric.aggregation_behavior,
        "joinable_via_utility_master": bool(getattr(metric, "joinable_via_utility_master", False)),
        "suitable_for_utility_benchmarking": bool(getattr(metric, "suitable_for_utility_benchmarking", False)),
        "publisher_imputed_zeros": bool(getattr(metric, "publisher_imputed_zeros", False)),
        "entity_scope": getattr(metric, "entity_scope", None),
        "geographic_scope": getattr(metric, "geographic_scope", None) or metric.geographic_grain,
        "rate_class_scope": getattr(metric, "rate_class_scope", None),
        "customer_scope": getattr(metric, "customer_scope", None),
        "system_boundary": getattr(metric, "system_boundary", None),
        "embedded_generation_context": getattr(metric, "embedded_generation_context", None),
        "publisher_slug": getattr(metric, "publisher_slug", None),
        "semantic_signature": {
            "measure": metric.measure_type,
            "unit": metric.unit_symbol or metric.unit,
            "entity_scope": getattr(metric, "entity_scope", None),
            "geographic_scope": getattr(metric, "geographic_scope", None) or metric.geographic_grain,
            "temporal_grain": metric.time_grain or metric.frequency,
            "aggregation_behavior": metric.aggregation_behavior,
            "customer_scope": getattr(metric, "customer_scope", None),
            "rate_class_scope": getattr(metric, "rate_class_scope", None),
            "system_boundary": getattr(metric, "system_boundary", None),
            "embedded_generation_context": getattr(metric, "embedded_generation_context", None),
            "publisher": getattr(metric, "publisher_slug", None) or publisher,
        },
        "trusted": metric.certification_status in {"validated", "certified"} and health.get("trustworthy", True),
        "upstream": health.get("upstream") or [],
        "active_source_dependencies": health.get("active_source_dependencies") or [row for row in sources if not row.get("planned")],
        "planned_source_dependencies": health.get("planned_source_dependencies") or [row for row in sources if row.get("planned")],
        "forecast_type": "DAY_AHEAD"
        if "day_ahead" in metric.slug or "dayahead" in metric.slug
        else "PRE_DISPATCH"
        if "predispatch" in metric.slug or "pre_dispatch" in metric.slug
        else None,
        "forecast_horizon": "target_interval_start - forecast_issue_timestamp" if metric.subdomain == "forecast" else None,
        "issue_time_definition": "IESO DocHeader/CreatedAt interpreted as EST" if metric.subdomain == "forecast" else None,
        "target_time_definition": "DeliveryDate + DeliveryHour (EST hour-ending 1–24)" if metric.subdomain == "forecast" else None,
        "actual_counterpart": "ontario_electricity_demand" if metric.subdomain == "forecast" else None,
        "comparability_status": None,
        "error_formula": metric.formula if "error" in metric.slug or metric.slug.startswith("forecast_") else None,
        "source_report": (
            "Day-Ahead Totals"
            if "day_ahead" in metric.slug
            else "Pre-dispatch Totals"
            if "predispatch" in metric.slug
            else "Real-time Totals"
            if "realtime" in metric.slug
            else None
        ),
        "report_revision_behaviour": (
            "Publisher file versions (_vN vs unversioned) are distinct artifacts; "
            "latest is determined by CreatedAt, not filename order. Pre-dispatch successive runs are not the same as publisher revisions."
            if metric.subdomain == "forecast"
            else None
        ),
        "certification": metric.certification_status,
        "products": [item["name"] for item in _products(db, metric.id)],
    }
    if metric.subdomain == "forecast":
        from data_platform.models.forecast import MetricComparability

        actual = db.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
        if actual:
            comp = db.scalar(
                select(MetricComparability).where(
                    MetricComparability.forecast_metric_id == metric.id,
                    MetricComparability.actual_metric_id == actual.id,
                )
            )
            if comp:
                payload["comparability_status"] = comp.comparability_status
    from data_platform.models.organization import MetricCrossComparability

    cross = db.scalars(
        select(MetricCrossComparability).where(
            or_(
                MetricCrossComparability.left_metric_id == metric.id,
                MetricCrossComparability.right_metric_id == metric.id,
            )
        )
    ).all()
    if cross:
        payload["cross_publisher_comparability"] = [
            {"status": row.comparability_status, "rationale": row.rationale, "transformation_certified": row.transformation_certified}
            for row in cross
        ]
        if payload.get("comparability_status") is None:
            payload["comparability_status"] = cross[0].comparability_status
    return payload


@router.get("", tags=["Metrics Governance", "Metrics Intelligence Matrix"])
def list_metrics(
    certification_status: str | None = None,
    trusted_only: bool = False,
    q: str | None = None,
    domain: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Metric).order_by(Metric.slug)
    if certification_status:
        stmt = stmt.where(Metric.certification_status == certification_status)
    if trusted_only:
        stmt = stmt.where(Metric.certification_status.in_(["validated", "certified"]))
    if domain:
        stmt = stmt.where(Metric.domain == domain)
    rows = db.scalars(stmt).all()
    if q:
        like = q.lower()
        rows = [
            row
            for row in rows
            if like in row.slug.lower()
            or like in row.display_name.lower()
            or like in (row.description or "").lower()
            or like in (row.business_definition or "").lower()
        ]
    return {
        "data": [_intelligence_row(db, row) for row in rows],
        "count": len(rows),
    }


@router.get("/{metric_slug}")
def get_metric(metric_slug: str, db: Session = Depends(get_db)) -> dict:
    return _intelligence_row(db, _metric_or_404(db, metric_slug))


@router.get("/{metric_slug}/health")
def get_metric_health(metric_slug: str, db: Session = Depends(get_db)) -> dict:
    return assess_metric(db, _metric_or_404(db, metric_slug))


@router.get("/{metric_slug}/lineage", tags=["Metrics Governance", "Lineage"])
def metric_lineage(metric_slug: str, db: Session = Depends(get_db)) -> dict:
    metric = _metric_or_404(db, metric_slug)
    nodes = [{"type": "Metric", "id": metric.slug, "label": metric.display_name}]
    edges = []
    seen = {( "Metric", metric.slug)}
    related = db.scalars(
        select(SemanticEdge).where(
            or_(SemanticEdge.source_entity_id == metric.slug, SemanticEdge.target_entity_id == metric.slug)
        )
    ).all()
    for edge in related:
        for entity_type, entity_id in (
            (edge.source_entity_type, edge.source_entity_id),
            (edge.target_entity_type, edge.target_entity_id),
        ):
            key = (entity_type, entity_id)
            if key not in seen:
                nodes.append({"type": entity_type, "id": entity_id, "label": entity_id})
                seen.add(key)
        edges.append(
            {
                "from_id": edge.source_entity_id,
                "to_id": edge.target_entity_id,
                "relationship": edge.relationship_type,
            }
        )
    return {
        "metric": metric.display_name,
        "metric_slug": metric.slug,
        "narrative": (
            f"{metric.display_name} is a {metric.certification_status} Ask Bhalo metric. "
            f"Formula: {metric.formula or metric.methodology}."
        ),
        "nodes": nodes,
        "edges": edges,
    }


@router.get("/{metric_slug}/relationships", tags=["Metrics Governance", "Metrics Intelligence Matrix"])
def metric_relationships(metric_slug: str, db: Session = Depends(get_db)) -> dict:
    metric = _metric_or_404(db, metric_slug)
    row = _intelligence_row(db, metric)
    return {
        "metric_slug": metric.slug,
        "source_datasets": row["source_datasets"],
        "source_fields": row["source_fields"],
        "canonical_data_elements": row["canonical_data_elements"],
        "glossary_terms": row["glossary_terms"],
        "data_products": row["data_products"],
        "related_metrics": row["related_metrics"],
        "transformations": row["transformations"],
    }
