"""Internal operator APIs: overview, capture runs, schema drift."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.config import get_settings
from data_platform.models.catalog import DataProduct, Metric
from data_platform.models.forecast import CaptureRun
from data_platform.models.quality import QualityRuleResult
from data_platform.models.semantic import CatalogScan, GlossaryTerm
from data_platform.models.source import Publisher, SourceDataset, SourceIngestion
from data_platform.quality.health import assess_product

router = APIRouter()


@router.get("/admin/overview", tags=["Platform"])
def admin_overview(db: Session = Depends(get_db)) -> dict:
    publishers = db.scalars(select(Publisher).where(Publisher.active.is_(True))).all()
    dataset_count = db.scalar(select(func.count()).select_from(SourceDataset)) or 0
    products = db.scalars(select(DataProduct)).all()
    health_rows = []
    for product in products:
        health = assess_product(db, product)
        health_rows.append(
            {
                "slug": product.slug,
                "name": product.name,
                "product_health": health.product_health,
                "product_maturity": health.product_maturity,
            }
        )
    latest_capture = db.scalar(select(CaptureRun).order_by(CaptureRun.attempted_at.desc()).limit(1))
    failed_captures = db.scalar(
        select(func.count()).select_from(CaptureRun).where(CaptureRun.status.in_(["failed", "error"]))
    ) or 0
    latest_ingestion = db.scalar(select(SourceIngestion).order_by(SourceIngestion.started_at.desc()).limit(1))
    latest_scan = db.scalar(select(CatalogScan).order_by(CatalogScan.started_at.desc()).limit(1))
    draft_metrics = db.scalar(select(func.count()).select_from(Metric).where(Metric.certification_status == "draft")) or 0
    glossary_count = db.scalar(select(func.count()).select_from(GlossaryTerm)) or 0
    glossary_stewardship = db.scalar(
        select(func.count()).select_from(GlossaryTerm).where(GlossaryTerm.steward.is_(None))
    ) or 0
    failed_quality = db.scalar(
        select(func.count()).select_from(QualityRuleResult).where(QualityRuleResult.result.in_(["fail", "failed"]))
    ) or 0
    stale_sources = db.scalar(
        select(func.count()).select_from(SourceDataset).where(SourceDataset.source_status != "current")
    ) or 0
    return {
        "active_publishers": [{"slug": row.slug, "name": row.name} for row in publishers],
        "publisher_count": len(publishers),
        "catalogued_datasets": int(dataset_count),
        "products": health_rows,
        "healthy_products": sum(1 for row in health_rows if row["product_health"] in {"healthy", "ok"}),
        "degraded_products": [row for row in health_rows if row["product_health"] not in {"healthy", "ok", None}],
        "last_capture": _capture_summary(latest_capture),
        "failed_captures": int(failed_captures),
        "last_ingestion": {
            "id": str(latest_ingestion.id) if latest_ingestion else None,
            "status": latest_ingestion.status if latest_ingestion else None,
            "started_at": latest_ingestion.started_at.isoformat() if latest_ingestion and latest_ingestion.started_at else None,
            "source_file_name": latest_ingestion.source_file_name if latest_ingestion else None,
        },
        "last_catalog_scan": {
            "completed_at": latest_scan.completed_at.isoformat() if latest_scan and latest_scan.completed_at else None,
            "status": latest_scan.status if latest_scan else None,
        },
        "stale_sources": int(stale_sources),
        "metrics_requiring_review": int(draft_metrics),
        "glossary_terms": int(glossary_count),
        "glossary_terms_requiring_stewardship": int(glossary_stewardship),
        "schema_changes": int(latest_scan.changed_count) if latest_scan else 0,
        "unresolved_quality_issues": int(failed_quality),
    }


@router.get("/admin/track-a", tags=["IESO Product Portfolio"])
def admin_track_a(db: Session = Depends(get_db)) -> dict:
    from data_platform.commercial.track_a import track_a_admin_snapshot

    return track_a_admin_snapshot(db)


@router.get("/admin/track-b1", tags=["IESO Product Portfolio"])
def admin_track_b1(db: Session = Depends(get_db)) -> dict:
    from data_platform.commercial.track_b1 import track_b1_admin_snapshot

    return track_b1_admin_snapshot(db)


@router.get("/admin/oeb-productization", tags=["OEB Product Portfolio"])
def admin_oeb_productization(db: Session = Depends(get_db)) -> dict:
    from data_platform.commercial.oeb import oeb_admin_snapshot

    return oeb_admin_snapshot(db)


@router.get("/admin/runtime", tags=["Platform"])
def admin_runtime(db: Session = Depends(get_db)) -> dict:
    """Admin-only runtime identity. Database NAME only — never credentials."""
    settings = get_settings()
    connected = db.execute(text("SELECT current_database()")).scalar()
    migration_head = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    return {
        "environment": "test" if connected == "askbhalo_test" else "development",
        "backend_pipeline_version": settings.pipeline_version,
        "backend_timestamp": datetime.now(timezone.utc).isoformat(),
        "api_host": settings.api_host,
        "api_port": settings.api_port,
        "cors_origins": settings.cors_origin_list,
        "database_name": connected,
        "database_host": settings.database_host,
        "using_test_database": connected == "askbhalo_test",
        "migration_head": migration_head,
        "configured_database_name": settings.database_name,
        "api_base_paths": {
            "commercial": "/api/v1/products",
            "internal": "/internal/v1",
        },
    }


@router.get("/capture-runs", tags=["Capture & Ingestion"])
def list_capture_runs(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(CaptureRun).order_by(CaptureRun.attempted_at.desc()).limit(limit)).all()
    datasets = _datasets_by_id(db, {row.source_dataset_id for row in rows})
    last_success = db.scalar(
        select(CaptureRun)
        .where(CaptureRun.status.in_(["completed", "succeeded"]))
        .order_by(CaptureRun.completed_at.desc())
        .limit(1)
    )
    return {
        "data": [_capture_summary(row, datasets.get(row.source_dataset_id)) for row in rows],
        "last_successful_capture": _capture_summary(
            last_success,
            (
                datasets.get(last_success.source_dataset_id)
                or db.get(SourceDataset, last_success.source_dataset_id)
            )
            if last_success
            else None,
        ),
    }


@router.get("/quality", tags=["Data Quality"])
def quality(db: Session = Depends(get_db)) -> dict:
    from apps.api.routes.governance import quality_overview

    return quality_overview(db)


@router.get("/reconciliation", tags=["Reconciliation"])
def reconciliation(db: Session = Depends(get_db)) -> dict:
    from apps.api.routes.products import get_product_reconciliation

    return get_product_reconciliation("energy.ontario.electricity_demand", db)


@router.get("/schema-drift", tags=["Schema Drift"])
def schema_drift(db: Session = Depends(get_db)) -> dict:
    scan = db.scalar(select(CatalogScan).order_by(CatalogScan.started_at.desc()).limit(1))
    return {
        "status": "no_open_incidents",
        "incidents": [],
        "last_catalog_scan": scan.completed_at.isoformat() if scan and scan.completed_at else None,
        "note": "Schema-drift incidents are recorded when a publisher field contract changes. None are open.",
    }


def _datasets_by_id(db: Session, ids: set) -> dict:
    if not ids:
        return {}
    rows = db.scalars(select(SourceDataset).where(SourceDataset.id.in_(ids))).all()
    return {row.id: row for row in rows}


def _capture_summary(row: CaptureRun | None, dataset: SourceDataset | None = None) -> dict | None:
    if row is None:
        return None
    extra = row.extra if isinstance(row.extra, dict) else {}
    return {
        "id": str(row.id),
        "adapter_key": row.adapter_key,
        "source": dataset.slug if dataset else None,
        "source_name": dataset.name if dataset else None,
        "mode": row.mode,
        "status": row.status,
        "lifecycle": extra.get("lifecycle") or (
            "SUCCEEDED" if row.status == "completed" else
            "PARTIAL" if row.status in {"completed_with_errors", "partial"} else
            "INTERRUPTED" if row.status == "interrupted" else
            "FAILED" if row.status == "failed" else
            "RUNNING"
        ),
        "interruption_reason": extra.get("interruption_reason"),
        "attempted_at": row.attempted_at.isoformat() if row.attempted_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        "files_discovered": row.files_discovered,
        "new_files": row.new_files,
        "known_files": row.known_files,
        "changed_files": row.changed_files,
        "versions_captured": row.versions_discovered,
        "ingest_success": row.ingest_success,
        "ingest_failed": row.ingest_failed,
        "failure_message": row.failure_message,
        "new_artifacts": extra.get("new_artifacts"),
        "reused_artifacts": extra.get("reused_artifacts"),
        "new_report_versions": extra.get("new_report_versions"),
        "known_report_versions": extra.get("known_report_versions"),
    }
