from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from data_platform.models.lineage import LineageEdge, Transformation, TransformationRun

TRANSFORMATIONS = [
    {
        "id": "normalize_column_name",
        "name": "Normalize column names",
        "description": "Map IESO header names to internal source-field names without changing values.",
        "version": "1.0.0",
        "code_reference": "data_platform.ingestion.sources.ieso.parser:parse_ieso_demand_csv",
        "origin": "ASK_BHALO_TRANSFORMATION",
    },
    {
        "id": "parse_market_date",
        "name": "Parse market date",
        "description": "Parse the IESO Date column as an ISO calendar date (YYYY-MM-DD).",
        "version": "1.0.0",
        "code_reference": "data_platform.ingestion.sources.ieso.demand:IESODemandAdapter.standardize",
    },
    {
        "id": "derive_hour_interval",
        "name": "Derive hour interval",
        "description": "Convert IESO hour-ending 1–24 into EST interval start/end and UTC timestamps.",
        "version": "1.0.0",
        "code_reference": "data_platform.ingestion.sources.ieso.time_model:hour_ending_to_intervals",
    },
    {
        "id": "convert_numeric_type",
        "name": "Convert numeric type",
        "description": "Cast Ontario Demand and Market Demand to numeric megawatts.",
        "version": "1.0.0",
        "code_reference": "data_platform.ingestion.sources.ieso.demand:_to_float",
    },
    {
        "id": "assign_geography",
        "name": "Assign geography",
        "description": "Bind each observation to the canonical Ontario geography identifier bhalo:geo:ca:on.",
        "version": "1.0.0",
        "code_reference": "data_platform.orchestration.pipeline:_to_curated_rows",
    },
    {
        "id": "standardize_unit",
        "name": "Standardize unit",
        "description": "Retain megawatts as published. No unit conversion is applied at hourly grain.",
        "version": "1.0.0",
        "code_reference": "data_platform.orchestration.pipeline:_to_curated_rows",
    },
    {
        "id": "derive_daily_demand",
        "name": "Derive daily demand",
        "description": "Aggregate hourly MW to daily average, min, peak, peak hour, and MWh energy-equivalent.",
        "version": "1.0.0",
        "code_reference": "data_platform.products.derived:rebuild_derived",
    },
    {
        "id": "derive_monthly_demand",
        "name": "Derive monthly demand",
        "description": "Aggregate hourly MW to monthly statistics with year-over-year comparison where history exists.",
        "version": "1.0.0",
        "code_reference": "data_platform.products.derived:rebuild_derived",
    },
    {
        "id": "derive_annual_demand",
        "name": "Derive annual demand",
        "description": "Aggregate hourly MW to annual statistics with year-over-year comparison where history exists.",
        "version": "1.0.0",
        "code_reference": "data_platform.products.derived:rebuild_derived",
    },
]


def seed_transformations(session: Session) -> None:
    for item in TRANSFORMATIONS:
        existing = session.get(Transformation, item["id"])
        if existing:
            existing.name = item["name"]
            existing.origin = item.get("origin") or existing.origin or "ASK_BHALO_TRANSFORMATION"
            existing.description = item["description"]
            existing.version = item["version"]
            existing.code_reference = item["code_reference"]
        else:
            session.add(Transformation(**{**item, "origin": item.get("origin") or "ASK_BHALO_TRANSFORMATION"}, active=True))


def record_transformation_runs(session: Session, ingestion_id, applied_at: datetime) -> None:
    for item in TRANSFORMATIONS:
        exists = (
            session.query(TransformationRun)
            .filter_by(transformation_id=item["id"], source_ingestion_id=ingestion_id)
            .one_or_none()
        )
        if exists is None:
            session.add(
                TransformationRun(
                    transformation_id=item["id"],
                    source_ingestion_id=ingestion_id,
                    applied_at=applied_at,
                )
            )


def write_ingestion_lineage(
    session: Session,
    *,
    ingestion_id,
    publisher_slug: str,
    dataset_slug: str,
    artifact_hash: str,
    product_slug: str,
    applied_at: datetime,
    quality_status: str = "passed",
) -> None:
    parsed_id = f"{ingestion_id}:parsed"
    standardized_id = f"{ingestion_id}:standardized"
    quality_id = f"{ingestion_id}:quality"
    curated_id = f"{ingestion_id}:curated"
    edges = [
        ("publisher", publisher_slug, "source_dataset", dataset_slug, "publishes"),
        ("source_dataset", dataset_slug, "raw_artifact", artifact_hash, "retrieved_as"),
        ("raw_artifact", artifact_hash, "source_ingestion", str(ingestion_id), "ingested_by"),
        ("source_ingestion", str(ingestion_id), "parsed_record", parsed_id, "parsed_to"),
        ("parsed_record", parsed_id, "standardized_record", standardized_id, "standardized_to"),
        ("standardized_record", standardized_id, "quality_decision", quality_id, "evaluated_by"),
        (
            "quality_decision",
            quality_id,
            "curated_record" if quality_status != "rejected" else "rejected_record",
            curated_id if quality_status != "rejected" else f"{ingestion_id}:rejected",
            "published_as" if quality_status != "rejected" else "rejected_as",
        ),
        (
            "curated_record" if quality_status != "rejected" else "rejected_record",
            curated_id if quality_status != "rejected" else f"{ingestion_id}:rejected",
            "metric",
            "ontario_electricity_demand",
            "feeds_metric",
        ),
        ("metric", "ontario_electricity_demand", "data_product", product_slug, "exposed_by"),
        ("source_ingestion", str(ingestion_id), "transformation", "standardize_unit", "processed_by"),
        ("transformation", "standardize_unit", "data_product", product_slug, "publishes_to"),
    ]
    for from_type, from_id, to_type, to_id, rel in edges:
        session.add(
            LineageEdge(
                source_ingestion_id=ingestion_id,
                from_entity_type=from_type,
                from_entity_id=from_id,
                to_entity_type=to_type,
                to_entity_id=to_id,
                relationship=rel,
                created_at=applied_at,
            )
        )
