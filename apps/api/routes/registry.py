from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.models.geography import Geography
from data_platform.models.source import Publisher, SourceDataset, SourceIngestion

router = APIRouter()


@router.get("/publishers", tags=["Publishers"])
def list_publishers(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Publisher).order_by(Publisher.slug)).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "slug": row.slug,
                "name": row.name,
                "jurisdiction": row.jurisdiction,
                "organization_type": row.organization_type,
                "publisher_type": row.publisher_type,
                "domain": row.domain,
                "homepage": row.homepage,
                "open_data_url": row.open_data_url,
                "status": row.status,
                "description": row.description,
                "active": row.active,
            }
            for row in rows
        ]
    }


@router.get("/publishers/{slug}", tags=["Publishers"])
def get_publisher(slug: str, db: Session = Depends(get_db)) -> dict:
    from fastapi import HTTPException
    from sqlalchemy import func

    from apps.api.routes.catalog import _publisher_catalog_summary

    row = db.scalar(select(Publisher).where(Publisher.slug == slug))
    if row is None:
        raise HTTPException(status_code=404, detail=f"Publisher not found: {slug}")
    if slug in {"oeb", "ieso"}:
        return _publisher_catalog_summary(db, slug)
    return {
        "publisher": row.name,
        "publisher_slug": row.slug,
        "jurisdiction": row.jurisdiction,
        "domain": row.domain,
        "publisher_type": row.publisher_type,
        "status": row.status,
        "homepage": row.homepage,
        "open_data_url": row.open_data_url,
        "description": row.description,
        "datasets_catalogued": int(
            db.scalar(select(func.count()).select_from(SourceDataset).where(SourceDataset.publisher_id == row.id)) or 0
        ),
        "commercial_products": 0,
    }


@router.get("/source-datasets", tags=["Source Catalog"])
def list_source_datasets(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(SourceDataset).order_by(SourceDataset.slug)).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "slug": row.slug,
                "name": row.name,
                "publisher_id": str(row.publisher_id),
                "domain": row.domain,
                "topic": row.topic,
                "jurisdiction": row.jurisdiction,
                "source_url": row.source_url,
                "access_method": row.access_method,
                "source_format": row.source_format,
                "expected_frequency": row.expected_frequency,
                "licence_name": row.licence_name,
                "authoritative_status": row.authoritative_status,
                "active": row.active,
                "last_seen_at": row.last_seen_at,
            }
            for row in rows
        ]
    }


@router.get("/geographies", tags=["Publishers"])
def list_geographies(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Geography).order_by(Geography.bhalo_id)).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "bhalo_id": row.bhalo_id,
                "slug": row.slug,
                "name": row.name,
                "geo_type": row.geo_type,
                "iso_code": row.iso_code,
                "jurisdiction_code": row.jurisdiction_code,
            }
            for row in rows
        ]
    }


@router.get("/ingestions", tags=["Capture & Ingestion"])
def list_ingestions(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)) -> dict:
    total = db.scalar(select(func.count()).select_from(SourceIngestion)) or 0
    rows = db.scalars(
        select(SourceIngestion).order_by(SourceIngestion.started_at.desc()).limit(limit)
    ).all()
    dataset_ids = {row.source_dataset_id for row in rows}
    datasets = {}
    if dataset_ids:
        datasets = {
            item.id: item
            for item in db.scalars(select(SourceDataset).where(SourceDataset.id.in_(dataset_ids))).all()
        }
    return {
        "total": int(total),
        "data": [
            {
                "id": str(row.id),
                "dataset": datasets[row.source_dataset_id].slug if row.source_dataset_id in datasets else None,
                "dataset_name": datasets[row.source_dataset_id].name if row.source_dataset_id in datasets else None,
                "status": row.status,
                "mode": row.mode,
                "source_file_name": row.source_file_name,
                "content_hash": row.content_hash,
                "row_count": row.row_count,
                "records_published": row.records_published,
                "source_records_discovered": row.source_records_discovered,
                "source_records_parsed": row.source_records_parsed,
                "source_records_standardized": row.source_records_standardized,
                "source_records_quality_rejected": row.source_records_quality_rejected,
                "source_records_published": row.source_records_published,
                "quality_origin": row.quality_origin,
                "completeness_state": row.completeness_state,
                "started_at": row.started_at,
                "completed_at": row.completed_at,
                "duration_ms": row.duration_ms,
                "error_message": row.error_message,
            }
            for row in rows
        ]
    }
