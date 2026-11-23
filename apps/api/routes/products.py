from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from apps.api.schemas import LineageEdgeOut, LineageNode, LineageResponse, ProductSummary, QualityItem
from data_platform.models.catalog import (
    DataProduct,
    DataProductMetric,
    DataProductSource,
    Metric,
    ProductDomain,
    ProductFamily,
    ProductFamilyMember,
)
from data_platform.models.curated import CuratedElectricityDemandHourly
from data_platform.models.lineage import LineageEdge, Transformation
from data_platform.models.quality import MissingObservation, QualityRuleResult
from data_platform.models.semantic import CoverageMatrixRow, CuratedAsset, DataElement, SemanticEdge
from data_platform.models.source import Publisher, SourceDataset, SourceIngestion
from data_platform.quality.health import assess_product

router = APIRouter(prefix="/data-products", tags=["Data Products"])

HOURLY_SCHEMA = {
    "grain": "one row per Ontario market date and hour-ending",
    "fields": [
        {"name": "market_date", "type": "date", "required": True},
        {"name": "hour_ending", "type": "integer", "required": True, "domain": "1-24"},
        {"name": "interval_start", "type": "timestamptz", "required": True, "timezone": "EST"},
        {"name": "interval_end", "type": "timestamptz", "required": True, "timezone": "EST"},
        {"name": "ontario_demand_mw", "type": "number", "required": True, "unit": "MW"},
        {"name": "market_demand_mw", "type": "number", "required": True, "unit": "MW"},
        {"name": "quality_status", "type": "string", "required": True},
    ],
}

FORECAST_SCHEMA = {
    "grain": "forecast issue × target market hour",
    "fields": [
        {"name": "target_timestamp", "type": "timestamptz"},
        {"name": "forecast_issue_timestamp", "type": "timestamptz"},
        {"name": "forecast_horizon_hours", "type": "number"},
        {"name": "forecast_stage", "type": "string", "domain": "DAY_AHEAD|INTRADAY"},
        {"name": "forecast_value_mw", "type": "number", "unit": "MW"},
        {"name": "metric", "type": "string"},
        {"name": "geography", "type": "string"},
        {"name": "quality_status", "type": "string"},
    ],
}


def _product_or_404(db: Session, slug: str) -> DataProduct:
    product = db.scalar(select(DataProduct).where(DataProduct.slug == slug))
    if product is None:
        raise HTTPException(status_code=404, detail=f"Data product not found: {slug}")
    return product


def _coverage(db: Session) -> tuple[date | None, date | None, datetime | None, str | None]:
    start, end, refreshed, quality = db.execute(
        select(
            func.min(CuratedElectricityDemandHourly.market_date),
            func.max(CuratedElectricityDemandHourly.market_date),
            func.max(CuratedElectricityDemandHourly.updated_at),
            func.max(CuratedElectricityDemandHourly.quality_status),
        )
    ).one()
    return start, end, refreshed, quality


def _publisher_name(db: Session, product: DataProduct) -> str | None:
    row = db.execute(
        select(Publisher.name)
        .join(SourceDataset, SourceDataset.publisher_id == Publisher.id)
        .join(DataProductSource, DataProductSource.source_dataset_id == SourceDataset.id)
        .where(DataProductSource.data_product_id == product.id)
        .limit(1)
    ).first()
    return row[0] if row else None


def _product_summary(db: Session, product: DataProduct) -> dict:
    start, end, refreshed, quality = _coverage(db)
    source_count = db.scalar(
        select(func.count()).select_from(DataProductSource).where(
            DataProductSource.data_product_id == product.id
        )
    )
    health = assess_product(db, product)
    family_name = None
    if getattr(product, "product_family_id", None):
        family = db.get(ProductFamily, product.product_family_id)
        family_name = family.name if family else None
    return ProductSummary(
        slug=product.slug,
        name=product.name,
        domain=product.domain,
        jurisdiction=product.jurisdiction,
        owner=product.owner,
        product_status=product.product_status,
        version=product.version,
        update_frequency=product.update_frequency,
        freshness_target=product.freshness_target,
        access_tier=product.access_tier,
        grain=product.grain,
        description=product.description,
        source_count=int(source_count or 0),
        last_refreshed_at=refreshed,
        historical_start=start,
        historical_end=end,
        quality_status=quality,
        publisher_name=_publisher_name(db, product),
        composition_status=product.composition_status,
        product_health=health.product_health,
        completeness_state=health.completeness_state,
        quality_origin=health.quality_origin,
        source_health=health.source_health,
        pipeline_health=health.pipeline_health,
        product_maturity=health.product_maturity or getattr(product, "product_maturity", None),
        product_coverage=health.product_coverage or getattr(product, "product_coverage", None),
        current_release_scope=getattr(product, "current_release_scope", None),
        product_family=family_name,
    ).model_dump()


@router.get("")
def list_data_products(db: Session = Depends(get_db)) -> dict:
    products = db.scalars(select(DataProduct).order_by(DataProduct.slug)).all()
    return {"data": [_product_summary(db, product) for product in products]}


@router.get("/{slug}")
def get_data_product(slug: str, db: Session = Depends(get_db)) -> dict:
    return _product_summary(db, _product_or_404(db, slug))


@router.get("/{slug}/health")
def get_product_health(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    health = assess_product(db, product)
    payload = health.to_dict()
    payload.update(
        {
            "product": product.name,
            "product_slug": product.slug,
            "product_maturity": health.product_maturity,
            "product_coverage": health.product_coverage,
            "current_release_scope": getattr(product, "current_release_scope", None),
            "freshness": health.freshness_state,
            "completeness": health.completeness_state,
            "last_successful_refresh": health.last_successful_refresh,
            "source_issues": health.source_issues,
            "bhalo_issues": health.bhalo_issues,
            "active_dependencies": health.active_dependencies,
            "planned_dependencies": health.planned_dependencies,
        }
    )
    return payload


@router.get("/{slug}/reconciliation", tags=["Data Products", "Reconciliation"])
def get_product_reconciliation(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    latest = db.scalar(select(SourceIngestion).order_by(SourceIngestion.started_at.desc()).limit(1))
    missing = db.scalars(
        select(MissingObservation)
        .where(MissingObservation.data_product_id == product.id)
        .order_by(MissingObservation.market_date, MissingObservation.hour_ending)
        .limit(50)
    ).all()
    recon = None
    if latest:
        recon = {
            "ingestion_id": str(latest.id),
            "ingestion_status": latest.status,
            "quality_origin": latest.quality_origin,
            "completeness_state": latest.completeness_state,
            "source_records_discovered": latest.source_records_discovered,
            "source_records_downloaded": latest.source_records_downloaded,
            "source_records_parsed": latest.source_records_parsed,
            "source_records_parse_failed": latest.source_records_parse_failed,
            "source_records_standardized": latest.source_records_standardized,
            "source_records_standardization_failed": latest.source_records_standardization_failed,
            "source_records_quality_rejected": latest.source_records_quality_rejected,
            "source_records_duplicate": latest.source_records_duplicate,
            "source_records_published": latest.source_records_published,
            "source_records_updated": latest.source_records_updated,
            "source_records_unchanged": latest.source_records_unchanged,
            "source_records": latest.source_records_discovered,
            "parsed_records": latest.source_records_parsed,
            "parse_failures": latest.source_records_parse_failed,
            "standardized_records": latest.source_records_standardized,
            "standardization_failures": latest.source_records_standardization_failed,
            "duplicate_records": latest.source_records_duplicate,
            "quality_rejections": latest.source_records_quality_rejected,
            "published_records": latest.source_records_published,
            "updated_records": latest.source_records_updated,
            "unchanged_records": latest.source_records_unchanged,
            "records_published": latest.records_published,
        }
    return {
        "product": product.name,
        "product_slug": product.slug,
        "latest_ingestion": recon,
        "documented_missing_observations": [
            {
                "market_date": row.market_date.isoformat(),
                "hour_ending": row.hour_ending,
                "completeness_state": row.completeness_state,
                "root_cause": row.root_cause,
                "quality_origin": row.quality_origin,
                "notes": row.notes,
            }
            for row in missing
        ],
    }


@router.get("/{slug}/schema")
def get_schema(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    return {
        "product": product.name,
        "product_slug": product.slug,
        "product_version": product.version,
        "contract_path": product.contract_path,
        "views": {
            "actual": HOURLY_SCHEMA,
            "forecast": FORECAST_SCHEMA,
        },
        "schema": HOURLY_SCHEMA,
    }


@router.get("/{slug}/quality", tags=["Data Products", "Data Quality"])
def get_quality(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    latest = db.scalar(select(SourceIngestion).order_by(SourceIngestion.started_at.desc()).limit(1))
    items: list[QualityItem] = []
    if latest:
        rows = db.scalars(
            select(QualityRuleResult)
            .where(QualityRuleResult.source_ingestion_id == latest.id)
            .order_by(QualityRuleResult.rule_id)
        ).all()
        items = [
            QualityItem(
                rule_id=row.rule_id,
                rule_name=row.rule_name,
                dimension=row.dimension,
                severity=row.severity,
                result=row.result,
                message=row.message,
                threshold=row.threshold,
                executed_at=row.executed_at,
            )
            for row in rows
        ]
    return {
        "product": product.name,
        "product_version": product.version,
        "ingestion_id": str(latest.id) if latest else None,
        "ingestion_status": latest.status if latest else None,
        "results": [item.model_dump() for item in items],
    }


@router.get("/{slug}/lineage", tags=["Data Products", "Lineage"])
def get_lineage(slug: str, db: Session = Depends(get_db)) -> LineageResponse:
    product = _product_or_404(db, slug)
    latest = db.scalar(select(SourceIngestion).order_by(SourceIngestion.started_at.desc()).limit(1))
    nodes = [
        LineageNode(type="publisher", id="ieso", label="Independent Electricity System Operator"),
        LineageNode(type="source_dataset", id="hourly_ontario_market_demand", label="Hourly Ontario and Market Demand"),
        LineageNode(type="data_product", id=product.slug, label=product.name),
    ]
    edges = [
        LineageEdgeOut(from_id="ieso", to_id="hourly_ontario_market_demand", relationship="publishes"),
        LineageEdgeOut(from_id="hourly_ontario_market_demand", to_id=product.slug, relationship="curated_into"),
    ]
    if latest:
        nodes.append(LineageNode(type="raw_artifact", id=latest.content_hash or "raw", label=latest.source_file_name or "raw artifact"))
        nodes.append(LineageNode(type="source_ingestion", id=str(latest.id), label=f"Ingestion {latest.status}"))
        edges = [
            LineageEdgeOut(from_id="ieso", to_id="hourly_ontario_market_demand", relationship="publishes"),
            LineageEdgeOut(from_id="hourly_ontario_market_demand", to_id=latest.content_hash or "raw", relationship="retrieved_as"),
            LineageEdgeOut(from_id=latest.content_hash or "raw", to_id=str(latest.id), relationship="ingested_by"),
            LineageEdgeOut(from_id=str(latest.id), to_id=product.slug, relationship="publishes_to"),
        ]
        stored = db.scalars(
            select(LineageEdge).where(LineageEdge.source_ingestion_id == latest.id)
        ).all()
        if stored:
            edges = [
                LineageEdgeOut(
                    from_id=item.from_entity_id,
                    to_id=item.to_entity_id,
                    relationship=item.relationship,
                )
                for item in stored
            ]
            node_ids = {(n.type, n.id) for n in nodes}
            for item in stored:
                for entity_type, entity_id in (
                    (item.from_entity_type, item.from_entity_id),
                    (item.to_entity_type, item.to_entity_id),
                ):
                    if (entity_type, entity_id) not in node_ids:
                        nodes.append(LineageNode(type=entity_type, id=entity_id, label=entity_id))
                        node_ids.add((entity_type, entity_id))
    transformations = db.scalars(select(Transformation).order_by(Transformation.id)).all()
    return LineageResponse(
        product=product.name,
        product_version=product.version,
        narrative=(
            "Independent Electricity System Operator publishes the Hourly Ontario and Market "
            "Demand CSV. Ask Bhalo stores an immutable raw snapshot, validates and standardizes "
            "the file, runs quality rules, and publishes the curated Ontario Electricity Demand product."
        ),
        nodes=nodes,
        edges=edges,
        latest_ingestion_id=str(latest.id) if latest else None,
        latest_ingestion_status=latest.status if latest else None,
        latest_content_hash=latest.content_hash if latest else None,
    )


@router.get("/{slug}/metrics")
def get_product_metrics(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    rows = db.execute(
        select(Metric, DataProductMetric.in_current_release)
        .join(DataProductMetric, DataProductMetric.metric_id == Metric.id)
        .where(DataProductMetric.data_product_id == product.id)
        .order_by(Metric.slug)
    ).all()
    commercial = [
        (row, in_release)
        for row, in_release in rows
        if in_release and row.certification_status in {"validated", "certified"}
    ]
    return {
        "product": product.name,
        "data": [
            {
                "slug": row.slug,
                "display_name": row.display_name,
                "description": row.description,
                "unit": row.unit,
                "unit_symbol": row.unit_symbol,
                "measure_type": row.measure_type,
                "aggregation_behavior": row.aggregation_behavior,
                "frequency": row.frequency,
                "methodology": row.methodology,
                "certification_status": row.certification_status,
                "formula": row.formula,
                "time_grain": row.time_grain,
                "trusted": True,
                "in_current_release": in_release,
            }
            for row, in_release in commercial
        ],
    }


@router.get("/{slug}/assets")
def get_product_assets(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    rows = db.scalars(
        select(CuratedAsset).where(CuratedAsset.data_product_id == product.id).order_by(CuratedAsset.slug)
    ).all()
    return {
        "product": product.name,
        "product_health": assess_product(db, product).product_health,
        "data": [
            {
                "slug": row.slug,
                "name": row.name,
                "description": row.description,
                "grain": row.grain,
                "measurement_type": row.measurement_type,
                "physical_table": row.physical_table,
                "contract_path": row.contract_path,
                "status": row.status,
                "lifecycle": getattr(row, "lifecycle", None),
                "in_current_contract": getattr(row, "in_current_contract", None),
                "health_status": row.health_status,
                "affects_product_health": bool(getattr(row, "lifecycle", None) == "ACTIVE" and getattr(row, "in_current_contract", False)),
            }
            for row in rows
        ],
    }


@router.get("/{slug}/sources")
def get_product_sources(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    rows = db.execute(
        select(
            SourceDataset,
            DataProductSource.role,
            DataProductSource.dependency_lifecycle,
            DataProductSource.required_for_current_release,
            DataProductSource.relationship_kind,
            DataProductSource.notes,
        )
        .join(DataProductSource, DataProductSource.source_dataset_id == SourceDataset.id)
        .where(DataProductSource.data_product_id == product.id)
        .order_by(DataProductSource.role, SourceDataset.name)
    ).all()
    return {
        "product": product.name,
        "data": [
            {
                "slug": dataset.slug,
                "name": dataset.name,
                "role": role,
                "dependency_lifecycle": lifecycle,
                "required_for_current_release": required,
                "relationship_kind": kind,
                "notes": notes,
                "source_status": dataset.source_status,
                "productization_status": dataset.productization_status,
                "source_url": dataset.source_url,
                "description": dataset.description,
            }
            for dataset, role, lifecycle, required, kind, notes in rows
        ],
    }


@router.get("/{slug}/dictionary", tags=["Data Products", "Data Dictionary"])
def get_product_dictionary(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    source_ids = select(DataProductSource.source_dataset_id).where(
        DataProductSource.data_product_id == product.id
    )
    fields = db.scalars(select(DataElement).where(DataElement.source_dataset_id.in_(source_ids))).all()
    return {
        "product": product.name,
        "data": [
            {
                "source_field_name": row.source_field_name,
                "canonical_field_name": row.canonical_field_name,
                "display_name": row.display_name,
                "unit": row.unit,
                "grain": row.grain,
                "source_definition": row.source_definition,
                "canonical_definition": row.canonical_definition,
            }
            for row in fields
        ],
    }


@router.get("/{slug}/coverage")
def get_product_coverage(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    rows = db.execute(
        select(
            SourceDataset.name,
            SourceDataset.slug,
            Metric.display_name,
            Metric.slug,
            CoverageMatrixRow.role,
            CoverageMatrixRow.dependency_lifecycle,
            CoverageMatrixRow.required_for_current_release,
            CoverageMatrixRow.relationship_kind,
        )
        .join(CoverageMatrixRow, CoverageMatrixRow.source_dataset_id == SourceDataset.id)
        .outerjoin(Metric, Metric.id == CoverageMatrixRow.metric_id)
        .where(CoverageMatrixRow.data_product_id == product.id)
        .order_by(SourceDataset.name)
    ).all()
    return {
        "product": product.name,
        "product_maturity": getattr(product, "product_maturity", None),
        "product_coverage": getattr(product, "product_coverage", None),
        "product_health": assess_product(db, product).product_health,
        "current_release_scope": getattr(product, "current_release_scope", None),
        "data": [
            {
                "data_product": product.name,
                "source": source_name,
                "source_slug": source_slug,
                "metric": metric_name,
                "metric_slug": metric_slug,
                "role": role,
                "dependency_lifecycle": lifecycle,
                "required_for_current_release": required,
                "relationship_kind": kind,
            }
            for source_name, source_slug, metric_name, metric_slug, role, lifecycle, required, kind in rows
        ],
    }


@router.get("/{slug}/relationships")
def get_product_relationships(slug: str, db: Session = Depends(get_db)) -> dict:
    product = _product_or_404(db, slug)
    edges = db.scalars(
        select(SemanticEdge).where(
            or_(SemanticEdge.source_entity_id == product.slug, SemanticEdge.target_entity_id == product.slug)
        )
    ).all()
    return {
        "product": product.name,
        "data": [
            {
                "source_entity_type": edge.source_entity_type,
                "source_entity_id": edge.source_entity_id,
                "relationship_type": edge.relationship_type,
                "target_entity_type": edge.target_entity_type,
                "target_entity_id": edge.target_entity_id,
            }
            for edge in edges
        ],
    }


family_router = APIRouter(prefix="/product-families", tags=["Data Products"])


@family_router.get("")
def list_product_families(db: Session = Depends(get_db)) -> dict:
    families = db.scalars(select(ProductFamily).order_by(ProductFamily.slug)).all()
    data = []
    for family in families:
        domain = db.get(ProductDomain, family.domain_id)
        members = db.scalars(
            select(ProductFamilyMember).where(ProductFamilyMember.family_id == family.id)
        ).all()
        data.append(
            {
                "slug": family.slug,
                "name": family.name,
                "description": family.description,
                "domain": domain.name if domain else None,
                "domain_slug": domain.slug if domain else None,
                "members": [
                    {
                        "planned_slug": row.planned_slug,
                        "planned_name": row.planned_name,
                        "member_status": row.member_status,
                        "data_product_id": str(row.data_product_id) if row.data_product_id else None,
                        "description": row.description,
                        "notes": row.notes,
                    }
                    for row in members
                ],
            }
        )
    return {"data": data}
