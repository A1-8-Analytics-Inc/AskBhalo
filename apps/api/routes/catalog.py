from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.models.catalog import DataProduct, DataProductSource, Metric
from data_platform.models.semantic import (
    CatalogScan,
    CatalogChange,
    CoverageMatrixRow,
    DatasetCategoryMap,
    DatasetFormat,
    DataElement,
    GlossaryTerm,
    SemanticEdge,
    SourcePrioritization,
)
from data_platform.models.organization import DatasetFile, ProductOpportunity
from data_platform.models.source import Publisher, SourceCategory, SourceDataset, SourceIngestion
from data_platform.models.forecast import CaptureRun, SourceReportVersion
from data_platform.quality.health import source_dependents

router = APIRouter(prefix="/sources", tags=["Source Catalog"])


def _publisher(db: Session, slug: str) -> Publisher:
    publisher = db.scalar(select(Publisher).where(Publisher.slug == slug))
    if publisher is None:
        raise HTTPException(status_code=404, detail=f"Publisher is not registered: {slug}")
    return publisher


def _ieso(db: Session) -> Publisher:
    return _publisher(db, "ieso")


def _formats(db: Session, dataset_id) -> list[dict]:
    rows = db.scalars(select(DatasetFormat).where(DatasetFormat.source_dataset_id == dataset_id)).all()
    return [{"format": row.format_name, "url": row.current_url} for row in rows]


def _category_name(db: Session, dataset: SourceDataset) -> str | None:
    if dataset.source_category_id is None:
        return None
    row = db.get(SourceCategory, dataset.source_category_id)
    return row.name if row else None


def _related_products(db: Session, dataset_id) -> list[dict]:
    rows = db.execute(
        select(DataProduct.slug, DataProduct.name, DataProductSource.role)
        .join(DataProductSource, DataProductSource.data_product_id == DataProduct.id)
        .where(DataProductSource.source_dataset_id == dataset_id)
    ).all()
    return [{"slug": slug, "name": name, "role": role} for slug, name, role in rows]


def _related_metrics(db: Session, dataset_id) -> list[dict]:
    rows = db.execute(
        select(Metric.slug, Metric.display_name, CoverageMatrixRow.role)
        .join(CoverageMatrixRow, CoverageMatrixRow.metric_id == Metric.id)
        .where(CoverageMatrixRow.source_dataset_id == dataset_id)
    ).all()
    return [{"slug": slug, "display_name": name, "role": role} for slug, name, role in rows]


def _serialize_dataset(db: Session, dataset: SourceDataset) -> dict:
    prio = db.get(SourcePrioritization, dataset.id)
    return {
        "id": str(dataset.id),
        "slug": dataset.slug,
        "name": dataset.name,
        "canonical_source_name": dataset.canonical_source_name,
        "description": dataset.description,
        "category": _category_name(db, dataset),
        "source_status": dataset.source_status,
        "source_health": dataset.source_health,
        "last_seen_at": dataset.last_seen_at,
        "productization_status": dataset.productization_status,
        "available_formats": _formats(db, dataset.id),
        "source_format": dataset.source_format,
        "report_frequency": dataset.report_frequency,
        "expected_frequency": dataset.expected_frequency,
        "historical_start": dataset.historical_start,
        "historical_end": dataset.historical_end,
        "historical_data_available": dataset.historical_data_available,
        "data_grain": dataset.data_grain,
        "geographic_coverage": dataset.geographic_coverage,
        "source_url": dataset.source_url,
        "report_description_url": dataset.report_description_url,
        "public_report_base_url": dataset.public_report_base_url,
        "access_method": dataset.access_method,
        "authoritative_status": dataset.authoritative_status,
        "licence_name": dataset.licence_name,
        "ingestion_priority": dataset.ingestion_priority,
        "is_featured": dataset.is_featured,
        "catalog_first_seen_at": dataset.catalog_first_seen_at,
        "catalog_last_seen_at": dataset.catalog_last_seen_at,
        "last_catalog_change_at": dataset.last_catalog_change_at,
        "identity_key": dataset.identity_key,
        "notes": dataset.notes,
        "dataset_family": getattr(dataset, "dataset_family", None),
        "regulatory_section": getattr(dataset, "regulatory_section", None),
        "energy_type": getattr(dataset, "energy_type", None),
        "regulated_entity_type": getattr(dataset, "regulated_entity_type", None),
        "subject_area": getattr(dataset, "subject_area", None),
        "current_file_url": getattr(dataset, "current_file_url", None),
        "archive_count": getattr(dataset, "archive_count", None),
        "historical_start_year": getattr(dataset, "historical_start_year", None),
        "last_publisher_update": getattr(dataset, "last_publisher_update", None),
        "access_level": getattr(dataset, "access_level", None),
        "profiling_status": getattr(dataset, "profiling_status", None),
        "catalog_change_status": getattr(dataset, "catalog_change_status", None),
        "commercial_relevance": getattr(dataset, "commercial_relevance", None),
        "publication_version": getattr(dataset, "publication_version", None),
        "correction_notice": getattr(dataset, "correction_notice", None),
        "licence": getattr(dataset, "licence", None) or dataset.licence_name,
        "products": _related_products(db, dataset.id),
        "metrics": _related_metrics(db, dataset.id),
        "prioritization": None
        if prio is None
        else {
            "weighted_score": prio.weighted_score,
            "priority_band": prio.priority_band,
            "customer_relevance": prio.customer_relevance,
            "product_relevance": prio.product_relevance,
            "commercial_potential": prio.commercial_potential,
            "historical_depth": prio.historical_depth,
            "implementation_complexity": prio.implementation_complexity,
        },
        "publication_frequency": dataset.reporting_frequency or dataset.report_frequency,
        "source_retention_type": getattr(dataset, "source_retention_type", None),
        "source_class": getattr(dataset, "source_class", None),
        "published_retention_days": getattr(dataset, "published_retention_days", None),
        "archive_available": getattr(dataset, "archive_available", None),
        "capture_priority": getattr(dataset, "capture_priority", None),
        "historical_loss_risk": getattr(dataset, "historical_loss_risk", None),
        "publisher_retention": {
            "type": getattr(dataset, "source_retention_type", None),
            "days": getattr(dataset, "published_retention_days", None),
            "archive_available": getattr(dataset, "archive_available", None),
        },
        "bhalo_retained_history": {
            "first_captured_at": getattr(dataset, "first_captured_at", None),
            "last_seen_publicly_at": getattr(dataset, "last_seen_publicly_at", None),
            "no_longer_in_public_window_at": getattr(dataset, "no_longer_in_public_window_at", None),
        },
    }


def _dataset_versions(db: Session, dataset_id) -> list[dict]:
    rows = db.scalars(
        select(SourceReportVersion)
        .where(SourceReportVersion.source_dataset_id == dataset_id)
        .order_by(SourceReportVersion.retrieved_at.desc())
        .limit(50)
    ).all()
    return [
        {
            "source_file_name": row.source_file_name,
            "publisher_version": row.publisher_version,
            "source_report_date": row.source_report_date.isoformat() if row.source_report_date else None,
            "report_created_at": row.report_created_at.isoformat() if row.report_created_at else None,
            "content_hash": row.content_hash,
            "is_latest_known_version": row.is_latest_known_version,
            "version_relationship": row.version_relationship,
            "first_captured_at": row.first_captured_at.isoformat() if row.first_captured_at else None,
            "last_seen_publicly_at": row.last_seen_publicly_at.isoformat() if row.last_seen_publicly_at else None,
            "no_longer_in_public_window_at": (
                row.no_longer_in_public_window_at.isoformat() if row.no_longer_in_public_window_at else None
            ),
        }
        for row in rows
    ]


def _latest_capture(db: Session, dataset_id) -> dict | None:
    row = db.scalar(
        select(CaptureRun)
        .where(CaptureRun.source_dataset_id == dataset_id)
        .order_by(CaptureRun.attempted_at.desc())
        .limit(1)
    )
    if row is None:
        return None
    return {
        "id": str(row.id),
        "mode": row.mode,
        "status": row.status,
        "attempted_at": row.attempted_at.isoformat(),
        "files_discovered": row.files_discovered,
        "new_files": row.new_files,
        "known_files": row.known_files,
        "changed_files": row.changed_files,
        "raw_artifacts_stored": row.raw_artifacts_stored,
        "ingest_success": row.ingest_success,
        "ingest_failed": row.ingest_failed,
        "quality_result": row.quality_result,
        "source_frontier": row.source_frontier,
    }


def _matching_dataset_ids(db: Session, q: str) -> set:
    like = f"%{q}%"
    ids = {
        row.id
        for row in db.scalars(
            select(SourceDataset).where(
                or_(
                    SourceDataset.name.ilike(like),
                    SourceDataset.description.ilike(like),
                    SourceDataset.slug.ilike(like),
                )
            )
        )
    }
    term_slugs = [
        row.slug
        for row in db.scalars(
            select(GlossaryTerm).where(
                or_(GlossaryTerm.term.ilike(like), GlossaryTerm.definition.ilike(like), GlossaryTerm.slug.ilike(like))
            )
        )
    ]
    metric_slugs = [
        row.slug
        for row in db.scalars(
            select(Metric).where(
                or_(Metric.display_name.ilike(like), Metric.slug.ilike(like), Metric.description.ilike(like))
            )
        )
    ]
    product_slugs = [
        row.slug
        for row in db.scalars(
            select(DataProduct).where(or_(DataProduct.name.ilike(like), DataProduct.slug.ilike(like)))
        )
    ]
    entity_ids = set(term_slugs + metric_slugs + product_slugs)
    if entity_ids:
        edges = db.scalars(
            select(SemanticEdge).where(
                or_(
                    SemanticEdge.source_entity_id.in_(entity_ids),
                    SemanticEdge.target_entity_id.in_(entity_ids),
                )
            )
        ).all()
        related = {edge.source_entity_id for edge in edges} | {edge.target_entity_id for edge in edges}
        for dataset in db.scalars(select(SourceDataset).where(SourceDataset.slug.in_(related))).all():
            ids.add(dataset.id)
        for link in db.scalars(
            select(DataProductSource).where(
                DataProductSource.data_product_id.in_(
                    select(DataProduct.id).where(DataProduct.slug.in_(product_slugs))
                )
            )
        ).all():
            ids.add(link.source_dataset_id)
        for link in db.scalars(
            select(CoverageMatrixRow).where(
                CoverageMatrixRow.metric_id.in_(select(Metric.id).where(Metric.slug.in_(metric_slugs)))
            )
        ).all():
            ids.add(link.source_dataset_id)
    return ids


@router.get("")
def list_publishers_sources(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Publisher).where(Publisher.active.is_(True)).order_by(Publisher.slug)).all()
    data = []
    for publisher in rows:
        count = db.scalar(
            select(func.count()).select_from(SourceDataset).where(SourceDataset.publisher_id == publisher.id)
        )
        data.append(
            {
                "slug": publisher.slug,
                "name": publisher.name,
                "jurisdiction": publisher.jurisdiction,
                "domain": publisher.domain or ("Electricity / Energy" if publisher.slug == "ieso" else publisher.organization_type),
                "publisher_type": publisher.publisher_type or publisher.organization_type,
                "status": publisher.status,
                "open_data_url": publisher.open_data_url,
                "dataset_count": int(count or 0),
                "href": f"/admin/sources/{publisher.slug}",
            }
        )
    return {"data": data}


@router.get("/ieso")
def ieso_catalog_summary(db: Session = Depends(get_db)) -> dict:
    publisher = _ieso(db)
    datasets = db.scalars(select(SourceDataset).where(SourceDataset.publisher_id == publisher.id)).all()
    scan = db.scalar(
        select(CatalogScan)
        .where(CatalogScan.publisher_id == publisher.id)
        .order_by(CatalogScan.started_at.desc())
        .limit(1)
    )
    by_status: dict[str, int] = {}
    for row in datasets:
        by_status[row.productization_status] = by_status.get(row.productization_status, 0) + 1
    by_category: dict[str, int] = {}
    for row in datasets:
        name = _category_name(db, row) or "Uncategorised"
        by_category[name] = by_category.get(name, 0) + 1
    return {
        "publisher": publisher.name,
        "publisher_slug": publisher.slug,
        "jurisdiction": "Ontario",
        "domain": "Electricity / Energy",
        "datasets_catalogued": len(datasets),
        "productized": by_status.get("productized", 0),
        "ingestion_ready": by_status.get("ingestion_ready", 0),
        "last_catalog_scan": None
        if scan is None
        else {
            "id": str(scan.id),
            "started_at": scan.started_at,
            "completed_at": scan.completed_at,
            "status": scan.status,
            "datasets_seen": scan.datasets_seen,
            "new_count": scan.new_count,
            "changed_count": scan.changed_count,
            "removed_count": scan.removed_count,
        },
        "by_productization_status": by_status,
        "by_category": by_category,
    }


@router.get("/ieso/datasets")
def ieso_datasets(
    category: str | None = None,
    source_status: str | None = Query(None, description="current, archived, historical, removed_from_directory"),
    format: str | None = None,
    frequency: str | None = None,
    historical_coverage: str | None = Query(None, description="yes, no, unknown"),
    productization_status: str | None = None,
    data_product: str | None = None,
    metric: str | None = None,
    ingestion_priority: int | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    publisher = _ieso(db)
    stmt = select(SourceDataset).where(SourceDataset.publisher_id == publisher.id)
    if category:
        cat = db.scalar(
            select(SourceCategory).where(
                SourceCategory.publisher_id == publisher.id,
                or_(SourceCategory.slug == category, func.lower(SourceCategory.name) == category.lower()),
            )
        )
        if cat is None:
            return {"data": [], "filters_applied": {"category": category}}
        mapped = select(DatasetCategoryMap.source_dataset_id).where(DatasetCategoryMap.category_id == cat.id)
        stmt = stmt.where(or_(SourceDataset.source_category_id == cat.id, SourceDataset.id.in_(mapped)))
    if source_status:
        stmt = stmt.where(SourceDataset.source_status == source_status)
    if frequency:
        stmt = stmt.where(
            or_(SourceDataset.report_frequency == frequency, SourceDataset.expected_frequency == frequency)
        )
    if productization_status:
        stmt = stmt.where(SourceDataset.productization_status == productization_status)
    if ingestion_priority is not None:
        stmt = stmt.where(SourceDataset.ingestion_priority == ingestion_priority)
    if historical_coverage == "yes":
        stmt = stmt.where(
            or_(SourceDataset.historical_data_available.is_(True), SourceDataset.historical_start.is_not(None))
        )
    elif historical_coverage == "no":
        stmt = stmt.where(
            SourceDataset.historical_data_available.is_(False), SourceDataset.historical_start.is_(None)
        )
    elif historical_coverage == "unknown":
        stmt = stmt.where(
            SourceDataset.historical_data_available.is_(None), SourceDataset.historical_start.is_(None)
        )
    if format:
        fmt_ids = select(DatasetFormat.source_dataset_id).where(func.lower(DatasetFormat.format_name) == format.lower())
        stmt = stmt.where(
            or_(SourceDataset.id.in_(fmt_ids), func.lower(SourceDataset.source_format) == format.lower())
        )
    if data_product:
        product = db.scalar(select(DataProduct).where(DataProduct.slug == data_product))
        if product is None:
            return {"data": []}
        stmt = stmt.where(
            SourceDataset.id.in_(
                select(DataProductSource.source_dataset_id).where(DataProductSource.data_product_id == product.id)
            )
        )
    if metric:
        metric_row = db.scalar(select(Metric).where(Metric.slug == metric))
        if metric_row is None:
            return {"data": []}
        stmt = stmt.where(
            SourceDataset.id.in_(
                select(CoverageMatrixRow.source_dataset_id).where(CoverageMatrixRow.metric_id == metric_row.id)
            )
        )
    rows = db.scalars(stmt.order_by(SourceDataset.topic, SourceDataset.name)).all()
    if q:
        allowed = _matching_dataset_ids(db, q)
        rows = [row for row in rows if row.id in allowed]
    return {"data": [_serialize_dataset(db, row) for row in rows], "count": len(rows)}


@router.get("/ieso/datasets/{slug}")
def ieso_dataset_detail(slug: str, db: Session = Depends(get_db)) -> dict:
    return _dataset_detail_payload(db, _ieso(db), slug, "IESO")


def _dataset_detail_payload(db: Session, publisher: Publisher, slug: str, label: str) -> dict:
    dataset = db.scalar(
        select(SourceDataset).where(SourceDataset.publisher_id == publisher.id, SourceDataset.slug == slug)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"{label} dataset not found: {slug}")
    fields = db.scalars(select(DataElement).where(DataElement.source_dataset_id == dataset.id)).all()
    glossary = []
    for edge in db.scalars(
        select(SemanticEdge).where(
            SemanticEdge.source_entity_id == dataset.slug,
            SemanticEdge.target_entity_type == "GlossaryTerm",
        )
    ).all():
        term = db.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == edge.target_entity_id))
        if term:
            glossary.append(
                {
                    "slug": term.slug,
                    "term": term.term,
                    "definition": term.canonical_definition,
                    "relationship": edge.relationship_type,
                }
            )
    if not glossary:
        for field in fields:
            if field.is_measure:
                if "ontario" in field.canonical_field_name:
                    term = db.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == "ontario_demand"))
                elif "market" in field.canonical_field_name:
                    term = db.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == "market_demand"))
                else:
                    term = None
                if term:
                    glossary.append(
                        {
                            "slug": term.slug,
                            "term": term.term,
                            "definition": term.canonical_definition,
                            "relationship": "FIELD_REPRESENTS_TERM",
                        }
                    )
    inbound = db.scalars(
        select(SemanticEdge).where(
            or_(
                SemanticEdge.source_entity_id == dataset.slug,
                SemanticEdge.target_entity_id == dataset.slug,
            )
        )
    ).all()
    return {
        **_serialize_dataset(db, dataset),
        "fields": [
            {
                "source_field_name": field.source_field_name,
                "canonical_field_name": field.canonical_field_name,
                "display_name": field.display_name,
                "description": field.description,
                "physical_data_type": field.physical_data_type,
                "canonical_data_type": field.canonical_data_type,
                "unit": field.unit,
                "grain": field.grain,
                "source_definition": field.source_definition,
                "canonical_definition": field.canonical_definition,
                "is_key": field.is_key,
                "is_measure": field.is_measure,
                "is_dimension": field.is_dimension,
                "status": field.status,
                "schema_version": field.schema_version,
            }
            for field in fields
        ],
        "glossary": glossary,
        "relationships": [
            {
                "source_entity_type": edge.source_entity_type,
                "source_entity_id": edge.source_entity_id,
                "relationship_type": edge.relationship_type,
                "target_entity_type": edge.target_entity_type,
                "target_entity_id": edge.target_entity_id,
            }
            for edge in inbound
        ],
        "quality": {
            "note": "Source-level quality distinguishes inherited publisher issues from Ask Bhalo processing issues.",
            "ingested": dataset.productization_status in {"raw_available", "standardized", "governed", "productized"},
            "source_health": dataset.source_health,
            "last_seen_at": dataset.last_seen_at,
        },
        "lineage": {
            "publisher": publisher.name,
            "dataset": dataset.name,
            "products": _related_products(db, dataset.id),
            "metrics": _related_metrics(db, dataset.id),
        },
        "versions": _dataset_versions(db, dataset.id),
        "latest_capture": _latest_capture(db, dataset.id),
        "files": _dataset_files(db, dataset.id),
        "potential_products": _potential_products(db, dataset),
    }


@router.get("/ieso/datasets/{slug}/health")
def ieso_dataset_health(slug: str, db: Session = Depends(get_db)) -> dict:
    publisher = _ieso(db)
    dataset = db.scalar(
        select(SourceDataset).where(SourceDataset.publisher_id == publisher.id, SourceDataset.slug == slug)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"IESO dataset not found: {slug}")
    return _source_health_payload(db, dataset)


@router.get("/ieso/datasets/{slug}/dependents")
def ieso_dataset_dependents(slug: str, db: Session = Depends(get_db)) -> dict:
    publisher = _ieso(db)
    dataset = db.scalar(
        select(SourceDataset).where(SourceDataset.publisher_id == publisher.id, SourceDataset.slug == slug)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"IESO dataset not found: {slug}")
    return source_dependents(db, dataset)


@router.get("/datasets/{slug}/health")
def source_dataset_health(slug: str, db: Session = Depends(get_db)) -> dict:
    dataset = db.scalar(select(SourceDataset).where(SourceDataset.slug == slug))
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"Source dataset not found: {slug}")
    return _source_health_payload(db, dataset)


@router.get("/datasets/{slug}/dependents")
def source_dataset_dependents(slug: str, db: Session = Depends(get_db)) -> dict:
    dataset = db.scalar(select(SourceDataset).where(SourceDataset.slug == slug))
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"Source dataset not found: {slug}")
    return source_dependents(db, dataset)


def _source_health_payload(db: Session, dataset: SourceDataset) -> dict:
    latest = db.scalar(
        select(SourceIngestion)
        .where(SourceIngestion.source_dataset_id == dataset.id)
        .order_by(SourceIngestion.started_at.desc())
        .limit(1)
    )
    last_success = db.scalar(
        select(SourceIngestion)
        .where(
            SourceIngestion.source_dataset_id == dataset.id,
            SourceIngestion.status.in_(["succeeded", "succeeded_duplicate"]),
        )
        .order_by(SourceIngestion.completed_at.desc())
        .limit(1)
    )
    dependents = source_dependents(db, dataset)
    return {
        "dataset_slug": dataset.slug,
        "dataset_name": dataset.name,
        "source_health": dataset.source_health,
        "last_seen_at": dataset.last_seen_at,
        "last_successful_ingestion": last_success.completed_at if last_success else None,
        "expected_publication": {
            "reporting_frequency": dataset.reporting_frequency or dataset.report_frequency,
            "expected_publication_delay_hours": dataset.expected_publication_delay_hours,
            "expected_complete_after_hours": dataset.expected_complete_after_hours,
            "market_timezone": dataset.market_timezone,
            "reporting_calendar": dataset.reporting_calendar,
            "partial_period_policy": dataset.partial_period_policy,
        },
        "observed_publication": {
            "source_modified_at": latest.source_modified_at if latest else None,
            "last_ingestion_status": latest.status if latest else None,
            "completeness_state": latest.completeness_state if latest else None,
            "quality_origin": latest.quality_origin if latest else None,
        },
        "dependent_products": dependents["dependent_products"],
        "dependent_metrics": dependents["dependent_metrics"],
    }


def _dataset_files(db: Session, dataset_id) -> list[dict]:
    rows = db.scalars(
        select(DatasetFile).where(DatasetFile.source_dataset_id == dataset_id).order_by(DatasetFile.file_role, DatasetFile.url)
    ).all()
    return [
        {
            "file_role": row.file_role,
            "url": row.url,
            "file_type": row.file_type,
            "label": row.label,
            "publication_date": row.publication_date,
            "publication_version": row.publication_version,
            "supersedes": row.supersedes,
            "correction_notice": row.correction_notice,
        }
        for row in rows
    ]


def _potential_products(db: Session, dataset: SourceDataset) -> list[dict]:
    rows = db.scalars(select(ProductOpportunity)).all()
    out = []
    blob = f"{dataset.name} {dataset.dataset_family or ''} {dataset.subject_area or ''}".lower()
    for row in rows:
        cluster = (row.source_cluster or "").lower()
        if dataset.dataset_family == "rrr" or any(part in blob for part in ("demand", "customer", "reliability", "quality", "utility", "mapping")):
            if row.status in {"DISCOVERY", "CONCEPT"} and not row.commercial_exposed:
                out.append(
                    {
                        "planned_slug": row.planned_slug,
                        "name": row.name,
                        "status": row.status,
                        "source_cluster": row.source_cluster,
                    }
                )
                break
    return out


def _publisher_catalog_summary(db: Session, slug: str) -> dict:
    publisher = _publisher(db, slug)
    datasets = db.scalars(select(SourceDataset).where(SourceDataset.publisher_id == publisher.id)).all()
    scan = db.scalar(
        select(CatalogScan)
        .where(CatalogScan.publisher_id == publisher.id)
        .order_by(CatalogScan.started_at.desc())
        .limit(1)
    )
    change_count = 0
    if scan is not None:
        change_count = int(
            db.scalar(select(func.count()).select_from(CatalogChange).where(CatalogChange.catalog_scan_id == scan.id)) or 0
        )
    by_status: dict[str, int] = {}
    by_profile: dict[str, int] = {}
    by_category: dict[str, int] = {}
    ingested = 0
    for row in datasets:
        by_status[row.productization_status] = by_status.get(row.productization_status, 0) + 1
        by_profile[row.profiling_status] = by_profile.get(row.profiling_status, 0) + 1
        name = _category_name(db, row) or "Uncategorised"
        by_category[name] = by_category.get(name, 0) + 1
        if row.productization_status in {"raw_available", "standardized", "governed", "productized"}:
            ingested += 1
    commercial = 0
    if slug == "ieso":
        commercial = by_status.get("productized", 0) and 1 or 0
    return {
        "publisher": publisher.name,
        "publisher_slug": publisher.slug,
        "jurisdiction": "Ontario",
        "domain": publisher.domain or "Energy & Utilities",
        "publisher_type": publisher.publisher_type or publisher.organization_type,
        "status": publisher.status,
        "homepage": publisher.homepage,
        "open_data_url": publisher.open_data_url,
        "datasets_catalogued": len(datasets),
        "profiled_datasets": by_profile.get("profiled", 0),
        "ingested_datasets": ingested,
        "commercial_products": commercial,
        "productized": by_status.get("productized", 0),
        "ingestion_ready": by_status.get("ingestion_ready", 0),
        "last_catalog_scan": None
        if scan is None
        else {
            "id": str(scan.id),
            "started_at": scan.started_at,
            "completed_at": scan.completed_at,
            "status": scan.status,
            "datasets_seen": scan.datasets_seen,
            "new_count": scan.new_count,
            "changed_count": scan.changed_count,
            "removed_count": scan.removed_count,
            "change_events": change_count,
        },
        "catalog_changes": change_count,
        "by_productization_status": by_status,
        "by_profiling_status": by_profile,
        "by_category": by_category,
    }


@router.get("/oeb")
def oeb_catalog_summary(db: Session = Depends(get_db)) -> dict:
    return _publisher_catalog_summary(db, "oeb")


@router.get("/oeb/datasets")
def oeb_datasets(
    subject: str | None = None,
    rrr_section: str | None = None,
    energy_type: str | None = None,
    format: str | None = None,
    frequency: str | None = None,
    historical_coverage: str | None = Query(None),
    profiling_status: str | None = None,
    productization_status: str | None = None,
    entity_type: str | None = None,
    metric: str | None = None,
    priority: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    publisher = _publisher(db, "oeb")
    stmt = select(SourceDataset).where(SourceDataset.publisher_id == publisher.id)
    if subject:
        stmt = stmt.where(
            or_(SourceDataset.subject_area == subject, SourceDataset.dataset_family == subject, SourceDataset.topic == subject)
        )
    if rrr_section:
        stmt = stmt.where(SourceDataset.regulatory_section == rrr_section)
    if energy_type:
        stmt = stmt.where(SourceDataset.energy_type == energy_type)
    if frequency:
        stmt = stmt.where(
            or_(SourceDataset.report_frequency == frequency, SourceDataset.expected_frequency == frequency)
        )
    if productization_status:
        stmt = stmt.where(SourceDataset.productization_status == productization_status)
    if profiling_status:
        stmt = stmt.where(SourceDataset.profiling_status == profiling_status)
    if entity_type:
        stmt = stmt.where(SourceDataset.regulated_entity_type == entity_type)
    if historical_coverage == "yes":
        stmt = stmt.where(
            or_(SourceDataset.historical_data_available.is_(True), SourceDataset.historical_start_year.is_not(None))
        )
    if format:
        fmt_ids = select(DatasetFormat.source_dataset_id).where(func.lower(DatasetFormat.format_name) == format.lower())
        stmt = stmt.where(
            or_(SourceDataset.id.in_(fmt_ids), func.lower(SourceDataset.source_format) == format.lower())
        )
    if metric:
        metric_row = db.scalar(select(Metric).where(Metric.slug == metric))
        if metric_row is None:
            return {"data": []}
        stmt = stmt.where(
            SourceDataset.id.in_(
                select(CoverageMatrixRow.source_dataset_id).where(CoverageMatrixRow.metric_id == metric_row.id)
            )
        )
    rows = db.scalars(stmt.order_by(SourceDataset.topic, SourceDataset.name)).all()
    if priority:
        rows = [
            row
            for row in rows
            if (db.get(SourcePrioritization, row.id) and db.get(SourcePrioritization, row.id).priority_band == priority)
            or (priority.lower() in {str(row.ingestion_priority), str(row.commercial_relevance)})
        ]
    if q:
        allowed = _matching_dataset_ids(db, q)
        rows = [row for row in rows if row.id in allowed]
    return {"data": [_serialize_dataset(db, row) for row in rows], "count": len(rows)}


@router.get("/oeb/datasets/{slug}")
def oeb_dataset_detail(slug: str, db: Session = Depends(get_db)) -> dict:
    return _dataset_detail_payload(db, _publisher(db, "oeb"), slug, "OEB")


@router.get("/oeb/datasets/{slug}/health")
def oeb_dataset_health(slug: str, db: Session = Depends(get_db)) -> dict:
    publisher = _publisher(db, "oeb")
    dataset = db.scalar(
        select(SourceDataset).where(SourceDataset.publisher_id == publisher.id, SourceDataset.slug == slug)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"OEB dataset not found: {slug}")
    return _source_health_payload(db, dataset)

