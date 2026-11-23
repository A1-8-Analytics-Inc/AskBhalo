from __future__ import annotations

import json
import time
import traceback
from datetime import datetime, timezone

import polars as pl
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.config import Settings, get_settings
from data_platform.exceptions import QualityFailureError, UnexpectedSchemaError
from data_platform.hashing import observation_id, sha256_hex
from data_platform.ingestion.base.types import FetchRequest
from data_platform.ingestion.sources.ieso.demand import IESODemandAdapter
from data_platform.ingestion.sources.ieso.parser import count_ieso_demand_data_rows
from data_platform.lineage.service import record_transformation_runs, write_ingestion_lineage
from data_platform.logging import get_logger
from data_platform.models.catalog import DataProduct, Metric
from data_platform.models.curated import CuratedElectricityDemandHourly
from data_platform.models.geography import Geography
from data_platform.models.quality import CompletenessAssessment, MissingObservation, QualityRuleResult, RecordFate
from data_platform.models.semantic import CuratedAsset
from data_platform.models.source import Publisher, RawArtifact, SourceDataset, SourceIngestion
from data_platform.models.standardized import StandardizedIesoDemandHourly
from data_platform.products.derived import rebuild_derived
from data_platform.quality import QualityContext, QualityEngine
from data_platform.quality.completeness import evaluate_hourly_completeness, present_keys_from_frame
from data_platform.quality.health import assess_product, persist_health_assessment
from data_platform.quality.publication import HOURLY_DEMAND_CSV_EXPECTATION, expectation_from_dataset
from data_platform.quality.reconciliation import ReconciliationCounts, split_standardized_frame
from data_platform.quality.rules import demand_quality_rules
from data_platform.storage import get_storage, utc_path_parts

logger = get_logger("pipeline")

ADAPTERS = {
    "ieso-demand": IESODemandAdapter,
}


class IngestionPipeline:
    def __init__(self, session: Session, settings: Settings | None = None):
        self.session = session
        self.settings = settings or get_settings()
        self.storage = get_storage(self.settings.raw_storage_path, self.settings.raw_storage_backend)

    def run(
        self,
        adapter_key: str = "ieso-demand",
        *,
        year: int | None = None,
        current: bool = False,
        local_path: str | None = None,
    ) -> SourceIngestion:
        if adapter_key not in ADAPTERS:
            raise ValueError(f"Unknown adapter '{adapter_key}'. Registered: {sorted(ADAPTERS)}")
        adapter = ADAPTERS[adapter_key](self.settings)
        started = datetime.now(timezone.utc)
        t0 = time.perf_counter()
        mode = "current" if current else ("historical" if year else "file")
        logger.info("ingestion_start", adapter=adapter_key, mode=mode, year=year)

        dataset = self._get_dataset(adapter.get_metadata().source_dataset_slug)
        ingestion = SourceIngestion(
            source_dataset_id=dataset.id,
            started_at=started,
            status="started",
            mode=mode,
            pipeline_version=self.settings.pipeline_version,
            created_at=started,
        )
        self.session.add(ingestion)
        self.session.flush()

        try:
            fetch = adapter.fetch(FetchRequest(current=current, year=year, local_path=local_path))
            content_hash = sha256_hex(fetch.payload)
            ingestion.source_file_name = fetch.original_filename
            ingestion.source_url = fetch.source_url
            ingestion.content_hash = content_hash
            ingestion.file_size_bytes = len(fetch.payload)
            ingestion.source_modified_at = fetch.source_modified_at
            ingestion.http_etag = fetch.http_etag
            ingestion.http_last_modified = fetch.http_last_modified

            existing_artifact = self.session.scalar(
                select(RawArtifact).where(RawArtifact.content_hash == content_hash)
            )
            year_part, month_part, day_part = utc_path_parts(fetch.retrieved_at)
            stamp = fetch.retrieved_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            key = (
                f"raw/ieso/hourly_ontario_market_demand/"
                f"{year_part}/{month_part}/{day_part}/{stamp}_{content_hash}.csv"
            )
            if existing_artifact:
                ingestion.raw_storage_path = existing_artifact.storage_path
                ingestion.duplicate_of_artifact = True
                logger.info(
                    "raw_duplicate_detected",
                    content_hash=content_hash,
                    existing_path=existing_artifact.storage_path,
                )
            else:
                stored = self.storage.put_if_absent(key, fetch.payload, content_type=fetch.content_type)
                artifact = RawArtifact(
                    source_dataset_id=dataset.id,
                    content_hash=content_hash,
                    storage_path=stored.key,
                    file_size_bytes=stored.size_bytes,
                    original_filename=fetch.original_filename,
                    source_url=fetch.source_url,
                    content_type=fetch.content_type,
                    first_seen_ingestion_id=ingestion.id,
                    created_at=fetch.retrieved_at,
                )
                self.session.add(artifact)
                ingestion.raw_storage_path = stored.key
                logger.info("raw_stored", path=stored.key, bytes=stored.size_bytes, hash=content_hash)

            validation = adapter.validate_source(fetch.payload)
            ingestion.schema_fingerprint = validation.schema_fingerprint
            if not validation.ok:
                ingestion.status = "source_invalid"
                ingestion.error_message = "; ".join(validation.errors)
                ingestion.completed_at = datetime.now(timezone.utc)
                ingestion.duration_ms = int((time.perf_counter() - t0) * 1000)
                ingestion.quality_origin = "SOURCE"
                logger.error("ingestion_failure", reason="unexpected_schema", errors=validation.errors)
                raise UnexpectedSchemaError(ingestion.error_message)

            discovered = count_ieso_demand_data_rows(fetch.payload)
            parsed = adapter.parse(fetch.payload)
            standardized = adapter.standardize(parsed)
            unique_valid, invalid_rows, duplicate_extra = split_standardized_frame(standardized)
            parse_failed = max(discovered - parsed.height, 0)
            ingestion.records_parsed = parsed.height
            ingestion.row_count = parsed.height
            ingestion.source_records_discovered = discovered
            ingestion.source_records_downloaded = discovered
            ingestion.source_records_parsed = parsed.height
            ingestion.source_records_parse_failed = parse_failed
            ingestion.source_records_standardized = unique_valid.height
            ingestion.source_records_standardization_failed = invalid_rows.height
            ingestion.source_records_duplicate = duplicate_extra

            geography = self.session.scalar(
                select(Geography).where(Geography.bhalo_id == self.settings.geography_bhalo_id)
            )
            product = self.session.scalar(
                select(DataProduct).where(DataProduct.slug == self.settings.product_slug)
            )
            metrics = self.session.scalars(select(Metric).where(Metric.active.is_(True))).all()
            if geography is None or product is None:
                raise RuntimeError("Registry seed is missing geography or data product. Run `askbhalo seed`.")

            quality_mode = "current" if current else "historical"
            last_success = self.session.scalar(
                select(SourceIngestion)
                .where(
                    SourceIngestion.source_dataset_id == dataset.id,
                    SourceIngestion.status.in_(["succeeded", "succeeded_duplicate"]),
                    SourceIngestion.id != ingestion.id,
                )
                .order_by(SourceIngestion.completed_at.desc())
                .limit(1)
            )
            expectation = expectation_from_dataset(dataset)
            if not expectation.uses_hour_ending_1_24:
                expectation = HOURLY_DEMAND_CSV_EXPECTATION
            quality_ctx = QualityContext(
                frame=standardized,
                target_dataset="std_ieso_demand_hourly",
                mode=quality_mode,
                freshness_target_hours=self.settings.freshness_target_hours,
                now=datetime.now(timezone.utc),
                source_dataset_id=str(dataset.id),
                source_ingestion_id=str(ingestion.id),
                geography_id=str(geography.id),
                metric_slugs=[m.slug for m in metrics],
                publication_expectation=expectation,
                source_modified_at=fetch.source_modified_at,
                last_successful_ingestion_at=last_success.completed_at if last_success else None,
                retrieved_at=fetch.retrieved_at,
            )
            engine = QualityEngine(demand_quality_rules())
            results = engine.run(quality_ctx)
            for result in results:
                self.session.add(
                    QualityRuleResult(
                        source_ingestion_id=ingestion.id,
                        rule_id=result.rule_id,
                        rule_name=result.rule_name,
                        dimension=result.dimension,
                        severity=result.severity,
                        description=result.description,
                        target_dataset=result.target_dataset,
                        threshold=result.threshold,
                        result=result.result,
                        observed_value=result.observed_value,
                        message=result.message,
                        details=_jsonable(result.details),
                        executed_at=result.executed_at,
                    )
                )
                if result.result in {"failed", "warning"}:
                    logger.warning(
                        "quality_failure" if result.result == "failed" else "quality_warning",
                        rule_id=result.rule_id,
                        severity=result.severity,
                        message=result.message,
                    )

            overall = engine.overall_status(results)
            self._upsert_standardized(dataset.id, ingestion.id, unique_valid, fetch.retrieved_at)
            now = datetime.now(timezone.utc)
            self._write_record_fates(
                ingestion_id=ingestion.id,
                invalid_rows=invalid_rows,
                duplicate_extra=duplicate_extra,
                now=now,
            )
            report = evaluate_hourly_completeness(
                present_keys_from_frame(unique_valid),
                now=now,
                mode=quality_mode,
                expectation=expectation,
                source_modified_at=fetch.source_modified_at,
                last_successful_ingestion_at=last_success.completed_at if last_success else None,
            )
            self._persist_completeness(dataset, product, ingestion, report, now)
            ingestion.completeness_state = report.completeness_state
            critical = engine.has_critical_failure(results)
            if critical:
                failed_ids = {item.rule_id for item in results if item.is_critical_failure}
                source_rules = {"DQ-DEMAND-002", "DQ-DEMAND-003", "DQ-DEMAND-004", "DQ-DEMAND-005", "DQ-DEMAND-006"}
                bhalo_rules = {"DQ-DEMAND-001", "DQ-DEMAND-009"}
                if failed_ids and failed_ids <= source_rules:
                    ingestion.quality_origin = "SOURCE"
                elif failed_ids and failed_ids <= bhalo_rules:
                    ingestion.quality_origin = "BHALO"
                else:
                    ingestion.quality_origin = "MIXED"
                ingestion.source_records_quality_rejected = unique_valid.height
                ingestion.source_records_published = 0
                ingestion.source_records_updated = 0
                ingestion.source_records_unchanged = 0
                self.session.add(
                    RecordFate(
                        source_ingestion_id=ingestion.id,
                        fate="QUALITY_REJECTED",
                        root_cause="QUALITY_REJECTION",
                        quality_origin=ingestion.quality_origin,
                        details={"rule_ids": sorted(failed_ids), "records": unique_valid.height},
                        created_at=now,
                    )
                )
            else:
                ingestion.source_records_quality_rejected = 0
                if report.completeness_state == "MISSING" and report.quality_origin == "SOURCE":
                    ingestion.quality_origin = "SOURCE"
                elif report.completeness_state in {"PROCESSING_LAG", "LATE"}:
                    ingestion.quality_origin = "BHALO"
                else:
                    ingestion.quality_origin = report.quality_origin

            record_transformation_runs(self.session, ingestion.id, now)
            write_ingestion_lineage(
                self.session,
                ingestion_id=ingestion.id,
                publisher_slug=adapter.get_metadata().publisher_slug,
                dataset_slug=dataset.slug,
                artifact_hash=content_hash,
                product_slug=product.slug,
                applied_at=now,
                quality_status="rejected" if critical else overall,
            )

            if critical:
                ingestion.status = "quality_failed"
                ingestion.error_message = "Critical data-quality rules failed; curated publication blocked."
                ingestion.completed_at = now
                ingestion.duration_ms = int((time.perf_counter() - t0) * 1000)
                ingestion.records_published = 0
                dataset.source_health = "degraded" if ingestion.quality_origin == "SOURCE" else "failed"
                self._refresh_operational_health(product, dataset, now)
                logger.error(
                    "ingestion_failure",
                    reason="quality_failure",
                    records=standardized.height,
                    duration_ms=ingestion.duration_ms,
                    reconciliation=ReconciliationCounts(
                        source_records_discovered=discovered,
                        source_records_parsed=parsed.height,
                        source_records_standardized=unique_valid.height,
                        source_records_quality_rejected=unique_valid.height,
                    ).to_dict(),
                )
                raise QualityFailureError(ingestion.error_message)

            published, updated, unchanged = self._upsert_curated(
                standardized=unique_valid,
                geography=geography,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                product_version=product.version,
                quality_status=overall,
                now=now,
            )
            rebuild_derived(
                self.session,
                geography_id=geography.id,
                product_version=product.version,
                now=now,
            )

            dataset.last_seen_at = now
            if dataset.first_seen_at is None:
                dataset.first_seen_at = now
            ingestion.status = "succeeded_duplicate" if ingestion.duplicate_of_artifact else "succeeded"
            ingestion.records_published = published + updated + unchanged
            ingestion.source_records_published = published
            ingestion.source_records_updated = updated
            ingestion.source_records_unchanged = unchanged
            ingestion.completed_at = now
            ingestion.duration_ms = int((time.perf_counter() - t0) * 1000)
            dataset.source_health = "healthy" if report.completeness_state in {"COMPLETE", "EXPECTED_PARTIAL"} else "degraded"
            self._refresh_operational_health(product, dataset, now)
            logger.info(
                "ingestion_success",
                adapter=adapter_key,
                records_processed=standardized.height,
                records_published=published,
                duration_ms=ingestion.duration_ms,
                content_hash=content_hash,
                quality_status=overall,
                completeness_state=report.completeness_state,
                reconciliation={
                    "discovered": discovered,
                    "parsed": parsed.height,
                    "standardized": unique_valid.height,
                    "rejected": 0,
                    "published": published,
                    "updated": updated,
                    "unchanged": unchanged,
                },
            )
            return ingestion
        except Exception as exc:
            if ingestion.status == "started":
                ingestion.status = "failed"
                ingestion.error_message = str(exc)
                ingestion.completed_at = datetime.now(timezone.utc)
                ingestion.duration_ms = int((time.perf_counter() - t0) * 1000)
                ingestion.quality_origin = ingestion.quality_origin or "BHALO"
                logger.error(
                    "ingestion_failure",
                    reason=type(exc).__name__,
                    error=str(exc),
                    traceback=traceback.format_exc(),
                )
            raise

    def _get_dataset(self, slug: str) -> SourceDataset:
        dataset = self.session.scalar(select(SourceDataset).where(SourceDataset.slug == slug))
        if dataset is None:
            raise RuntimeError(f"Source dataset '{slug}' is not registered. Run `askbhalo seed`.")
        publisher = self.session.get(Publisher, dataset.publisher_id)
        if publisher is None:
            raise RuntimeError("Publisher missing for registered source dataset.")
        return dataset

    def _upsert_standardized(self, dataset_id, ingestion_id, frame: pl.DataFrame, now: datetime) -> None:
        rows = []
        for row in frame.iter_rows(named=True):
            rows.append(
                {
                    "source_dataset_id": dataset_id,
                    "source_ingestion_id": ingestion_id,
                    "market_date": row["market_date"],
                    "hour_ending": int(row["hour_ending"]),
                    "ontario_demand_mw": row["ontario_demand_mw"],
                    "market_demand_mw": row["market_demand_mw"],
                    "interval_start_local": row["interval_start_local"],
                    "interval_end_local": row["interval_end_local"],
                    "interval_start_utc": row["interval_start_utc"],
                    "interval_end_utc": row["interval_end_utc"],
                    "timezone": row["timezone"],
                    "source_row_number": row["source_row_number"],
                    "source_record_reference": row["source_record_reference"],
                    "created_at": now,
                }
            )
        if not rows:
            return
        for chunk in _chunks(rows, 400):
            stmt = insert(StandardizedIesoDemandHourly).values(chunk)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_std_ieso_demand_grain",
                set_={
                    "source_ingestion_id": stmt.excluded.source_ingestion_id,
                    "ontario_demand_mw": stmt.excluded.ontario_demand_mw,
                    "market_demand_mw": stmt.excluded.market_demand_mw,
                    "interval_start_local": stmt.excluded.interval_start_local,
                    "interval_end_local": stmt.excluded.interval_end_local,
                    "interval_start_utc": stmt.excluded.interval_start_utc,
                    "interval_end_utc": stmt.excluded.interval_end_utc,
                    "timezone": stmt.excluded.timezone,
                    "source_row_number": stmt.excluded.source_row_number,
                    "source_record_reference": stmt.excluded.source_record_reference,
                    "created_at": stmt.excluded.created_at,
                },
            )
            self.session.execute(stmt)

    def _upsert_curated(
        self,
        *,
        standardized: pl.DataFrame,
        geography: Geography,
        dataset_id,
        ingestion_id,
        product_version: str,
        quality_status: str,
        now: datetime,
    ) -> tuple[int, int, int]:
        rows = []
        for row in standardized.iter_rows(named=True):
            market_date = row["market_date"]
            hour_ending = int(row["hour_ending"])
            rows.append(
                {
                    "observation_id": observation_id(
                        geography.bhalo_id, market_date.isoformat(), hour_ending
                    ),
                    "jurisdiction_code": geography.jurisdiction_code,
                    "geography_id": geography.id,
                    "market_date": market_date,
                    "hour_ending": hour_ending,
                    "interval_start_local": row["interval_start_local"],
                    "interval_end_local": row["interval_end_local"],
                    "interval_start_utc": row["interval_start_utc"],
                    "interval_end_utc": row["interval_end_utc"],
                    "timezone": row["timezone"],
                    "ontario_demand_mw": row["ontario_demand_mw"],
                    "market_demand_mw": row["market_demand_mw"],
                    "source_dataset_id": dataset_id,
                    "source_ingestion_id": ingestion_id,
                    "source_record_reference": row["source_record_reference"],
                    "data_product_version": product_version,
                    "quality_status": quality_status,
                    "created_at": now,
                    "updated_at": now,
                }
            )
        if not rows:
            return 0, 0, 0
        ids = [row["observation_id"] for row in rows]
        existing_rows = self.session.scalars(
            select(CuratedElectricityDemandHourly).where(
                CuratedElectricityDemandHourly.observation_id.in_(ids)
            )
        ).all()
        existing = {
            row.observation_id: (float(row.ontario_demand_mw), float(row.market_demand_mw))
            for row in existing_rows
        }
        published = updated = unchanged = 0
        for row in rows:
            prev = existing.get(row["observation_id"])
            if prev is None:
                published += 1
            elif prev == (float(row["ontario_demand_mw"]), float(row["market_demand_mw"])):
                unchanged += 1
            else:
                updated += 1
        for chunk in _chunks(rows, 400):
            stmt = insert(CuratedElectricityDemandHourly).values(chunk)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_cur_demand_hourly_grain",
                set_={
                    "ontario_demand_mw": stmt.excluded.ontario_demand_mw,
                    "market_demand_mw": stmt.excluded.market_demand_mw,
                    "interval_start_local": stmt.excluded.interval_start_local,
                    "interval_end_local": stmt.excluded.interval_end_local,
                    "interval_start_utc": stmt.excluded.interval_start_utc,
                    "interval_end_utc": stmt.excluded.interval_end_utc,
                    "timezone": stmt.excluded.timezone,
                    "source_ingestion_id": stmt.excluded.source_ingestion_id,
                    "source_record_reference": stmt.excluded.source_record_reference,
                    "data_product_version": stmt.excluded.data_product_version,
                    "quality_status": stmt.excluded.quality_status,
                    "updated_at": stmt.excluded.updated_at,
                },
            )
            self.session.execute(stmt)
        return published, updated, unchanged

    def _write_record_fates(self, *, ingestion_id, invalid_rows, duplicate_extra: int, now: datetime) -> None:
        if invalid_rows.height:
            for row in invalid_rows.iter_rows(named=True):
                self.session.add(
                    RecordFate(
                        source_ingestion_id=ingestion_id,
                        source_row_number=row.get("source_row_number"),
                        source_record_reference=row.get("source_record_reference"),
                        fate="STANDARDIZATION_FAILED",
                        root_cause="STANDARDIZATION_FAILURE",
                        quality_origin="SOURCE",
                        details={
                            "source_date_raw": row.get("source_date_raw"),
                            "source_hour_raw": row.get("source_hour_raw"),
                        },
                        created_at=now,
                    )
                )
        if duplicate_extra:
            self.session.add(
                RecordFate(
                    source_ingestion_id=ingestion_id,
                    fate="DUPLICATE",
                    root_cause="SOURCE_DUPLICATE",
                    quality_origin="SOURCE",
                    details={"duplicate_extra_rows": duplicate_extra},
                    created_at=now,
                )
            )

    def _persist_completeness(self, dataset, product, ingestion, report, now: datetime) -> None:
        self.session.add(
            CompletenessAssessment(
                source_dataset_id=dataset.id,
                source_ingestion_id=ingestion.id,
                data_product_id=product.id,
                completeness_state=report.completeness_state,
                quality_origin=report.quality_origin,
                timeliness_state=report.timeliness_state,
                expected_closed=report.expected_closed,
                observed_closed=report.observed_closed,
                expected_partial_count=report.expected_partial_count,
                missing_count=report.missing_count,
                details=report.to_dict(),
                assessed_at=now,
            )
        )
        for period in report.missing_periods:
            existing = self.session.scalar(
                select(MissingObservation).where(
                    MissingObservation.source_dataset_id == dataset.id,
                    MissingObservation.market_date == period.market_date,
                    MissingObservation.hour_ending == period.hour_ending,
                )
            )
            if existing:
                existing.last_detected_at = now
                existing.completeness_state = period.completeness_state
                existing.root_cause = period.root_cause
                existing.quality_origin = period.quality_origin
                existing.source_ingestion_id = ingestion.id
                existing.notes = period.notes
            else:
                self.session.add(
                    MissingObservation(
                        source_dataset_id=dataset.id,
                        source_ingestion_id=ingestion.id,
                        data_product_id=product.id,
                        market_date=period.market_date,
                        hour_ending=period.hour_ending,
                        completeness_state=period.completeness_state,
                        root_cause=period.root_cause,
                        quality_origin=period.quality_origin,
                        notes=period.notes,
                        first_detected_at=now,
                        last_detected_at=now,
                    )
                )

    def _refresh_operational_health(self, product: DataProduct, dataset: SourceDataset, now: datetime) -> None:
        health = assess_product(self.session, product)
        product.product_health = health.product_health
        persist_health_assessment(
            self.session,
            entity_type="DataProduct",
            entity_id=product.slug,
            health=health,
            assessed_at=now,
        )
        persist_health_assessment(
            self.session,
            entity_type="SourceDataset",
            entity_id=dataset.slug,
            health=health,
            assessed_at=now,
        )
        asset = self.session.scalar(
            select(CuratedAsset).where(
                CuratedAsset.data_product_id == product.id,
                CuratedAsset.slug == "energy_ontario_system_demand_hourly",
            )
        )
        if asset:
            asset.health_status = health.dataset_health
        for metric in self.session.scalars(
            select(Metric).where(Metric.slug.in_(["ontario_electricity_demand", "market_demand"]))
        ).all():
            metric.metric_health = health.metric_health
            if health.product_health in {"healthy", "degraded"} and dataset.source_health != "failed":
                metric.last_successful_calculation = now


def _chunks(items: list, size: int):
    for index in range(0, len(items), size):
        yield items[index : index + size]


def _jsonable(value):
    if value is None:
        return None
    return json.loads(json.dumps(value, default=str))
