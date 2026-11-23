"""FSA supporting asset materialization for Product 5."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.ingestion.sources.ieso.fsa_parser import kwh_to_mwh
from data_platform.models.track_a import CuratedFsaSmallCustomerHourly, StandardizedIesoFsaHourly


def _aware(value):
    if value is None:
        return None
    if getattr(value, "tzinfo", None) is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def persist_fsa_rows(session: Session, *, dataset_id, ingestion_id, version_id, raw_artifact_id, rows: list[dict]) -> int:
    now = datetime.now(timezone.utc)
    std_rows = []
    curated_rows = []
    for row in rows:
        if not row.get("geographic_area_code"):
            continue
        published_at = _aware(row.get("published_at"))
        consumption_date = row["consumption_date"]
        lag = None
        if published_at is not None:
            pub_date = published_at.date() if hasattr(published_at, "date") else published_at
            lag = (pub_date - consumption_date).days
        std_rows.append(
            {
                "id": uuid.uuid4(),
                "source_dataset_id": dataset_id,
                "source_ingestion_id": ingestion_id,
                "source_report_version_id": version_id,
                "raw_artifact_id": raw_artifact_id,
                "consumption_date": consumption_date,
                "hour_ending": row["hour_ending"],
                "geographic_area_code": row["geographic_area_code"],
                "geographic_precision": row["geographic_precision"],
                "customer_type": row.get("customer_type") or "UNKNOWN",
                "price_plan": row.get("price_plan") or "UNKNOWN",
                "total_consumption_kwh": row.get("total_consumption_kwh"),
                "premise_count": row.get("premise_count"),
                "source_value_status": row["source_value_status"],
                "published_at": published_at,
                "source_period": row.get("source_period"),
                "created_at": now,
            }
        )
        curated_rows.append(
            {
                "id": uuid.uuid4(),
                "source_dataset_id": dataset_id,
                "source_report_version_id": version_id,
                "raw_artifact_id": raw_artifact_id,
                "consumption_date": consumption_date,
                "hour_ending": row["hour_ending"],
                "geographic_area_code": row["geographic_area_code"],
                "geographic_precision": row["geographic_precision"],
                "customer_type": row.get("customer_type") or "UNKNOWN",
                "price_plan": row.get("price_plan") or "UNKNOWN",
                "total_consumption_kwh": row.get("total_consumption_kwh"),
                "premise_count": row.get("premise_count"),
                "fsa_consumption_mwh": kwh_to_mwh(row.get("total_consumption_kwh")),
                "source_value_status": row["source_value_status"],
                "published_at": published_at,
                "source_period": row.get("source_period"),
                "source_lag_days": lag,
                "quality_status": "expected_source_lag" if lag and lag > 40 else "validated",
                "created_at": now,
            }
        )
    if not std_rows:
        return 0
    session.execute(insert(StandardizedIesoFsaHourly).on_conflict_do_nothing(constraint="uq_std_ieso_fsa_hourly_grain"), std_rows)
    session.execute(
        insert(CuratedFsaSmallCustomerHourly).on_conflict_do_nothing(constraint="uq_cur_fsa_small_customer_hourly_grain"),
        curated_rows,
    )
    return len(curated_rows)
