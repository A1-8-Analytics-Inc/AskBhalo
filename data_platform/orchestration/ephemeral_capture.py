"""Ephemeral IESO Totals capture: list, retrieve, version, standardize, publish.

Idempotent on (source_dataset, filename, content_hash). Publisher versions are
never deleted when a newer file appears. XML is the structured parse format.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import httpx
import polars as pl
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.config import Settings, get_settings
from data_platform.exceptions import AskBhaloError, SourceUnavailableError
from data_platform.forecast import error_is_publishable, get_comparability, signed_error_mw
from data_platform.hashing import forecast_observation_id, realtime_observation_id, sha256_hex
from data_platform.ingestion.raw_artifacts import get_or_create_raw_artifact
from data_platform.ingestion.sources.ieso.time_model import IESO_TIME_CONVENTION
from data_platform.ingestion.sources.ieso.totals_listing import (
    ListedArtifact,
    parse_publisher_filename,
    parse_report_directory,
    xml_artifacts,
)
from data_platform.ingestion.sources.ieso.totals_parser import (
    ParsedTotalsReport,
    forecast_horizon,
    parse_totals_xml,
)
from data_platform.logging import get_logger
from data_platform.models.catalog import DataProduct, Metric
from data_platform.models.curated import CuratedElectricityDemandHourly
from data_platform.models.forecast import (
    CaptureRun,
    CuratedForecastObservation,
    CuratedRealtimeInterval,
    ForecastActualAlignment,
    SourceReportVersion,
    StandardizedIesoRealtimeInterval,
    StandardizedIesoTotalsHourly,
)
from data_platform.models.geography import Geography
from data_platform.models.quality import QualityRuleResult
from data_platform.models.semantic import CuratedAsset
from data_platform.models.source import RawArtifact, SourceDataset, SourceIngestion
from data_platform.quality import QualityContext, QualityEngine
from data_platform.quality.forecast_rules import forecast_quality_rules, realtime_quality_rules
from data_platform.quality.health import assess_product, persist_health_assessment
from data_platform.storage import get_storage

logger = get_logger("ephemeral_capture")

CAPTURE_TARGETS = {
    "ieso-dayahead": {
        "adapter_key": "ieso-dayahead",
        "needles": ("day-ahead totals",),
        "listing_url": "https://reports-public.ieso.ca/public/DATotals/",
        "forecast_type": "DAY_AHEAD",
        "kind": "forecast",
        "metric_slug": "ieso_day_ahead_total_load",
        "asset_slug": "energy_ontario_demand_forecast_dayahead_hourly",
        "storage_prefix": "raw/ieso/day_ahead_totals",
    },
    "ieso-predispatch": {
        "adapter_key": "ieso-predispatch",
        "needles": ("pre-dispatch totals",),
        "listing_url": "https://reports-public.ieso.ca/public/PredispTotals/",
        "forecast_type": "PRE_DISPATCH",
        "kind": "forecast",
        "metric_slug": "ieso_predispatch_total_load",
        "asset_slug": "energy_ontario_demand_forecast_predispatch_hourly",
        "storage_prefix": "raw/ieso/predispatch_totals",
    },
    "ieso-realtime-totals": {
        "adapter_key": "ieso-realtime-totals",
        "needles": ("real-time totals",),
        "listing_url": "https://reports-public.ieso.ca/public/RealtimeTotals/",
        "forecast_type": None,
        "kind": "realtime",
        "metric_slug": "ieso_realtime_ontario_demand",
        "asset_slug": "energy_ontario_system_demand_realtime",
        "storage_prefix": "raw/ieso/realtime_totals",
    },
}

EPHEMERAL_ADAPTERS = tuple(CAPTURE_TARGETS)


class EphemeralCapturePipeline:
    def __init__(self, session: Session, settings: Settings | None = None, client: httpx.Client | None = None):
        self.session = session
        self.settings = settings or get_settings()
        self.storage = get_storage(self.settings.raw_storage_path, self.settings.raw_storage_backend)
        self._client = client

    def run(
        self,
        adapter_key: str,
        *,
        current: bool = False,
        backfill_window: bool = False,
        local_path: str | None = None,
        listing_html: str | None = None,
    ) -> CaptureRun:
        if adapter_key not in CAPTURE_TARGETS:
            raise ValueError(f"Unknown ephemeral adapter '{adapter_key}'. Registered: {sorted(CAPTURE_TARGETS)}")
        spec = CAPTURE_TARGETS[adapter_key]
        dataset = self._find_dataset(spec["needles"])
        started = datetime.now(timezone.utc)
        mode = "file" if local_path else ("current" if current else "backfill-window")
        run = CaptureRun(
            source_dataset_id=dataset.id,
            adapter_key=adapter_key,
            mode=mode,
            attempted_at=started,
            status="started",
            created_at=started,
        )
        self.session.add(run)
        self.session.flush()
        t0 = time.perf_counter()
        try:
            artifacts = self._discover(spec, current=current, local_path=local_path, listing_html=listing_html)
            run.files_discovered = len(artifacts)
            run.versions_discovered = sum(1 for item in artifacts if item.publisher_version is not None)
            frontier_dates = [item.datestamp.isoformat() for item in artifacts if item.datestamp]
            run.source_frontier = max(frontier_dates) if frontier_dates else ("current" if artifacts else None)
            quality_statuses: list[str] = []
            for item in artifacts:
                result = self._capture_artifact(spec, dataset, run, item)
                quality_statuses.append(result)
                # Commit per artifact so a long rolling-window backfill is restartable
                # and does not hold thousands of unpublished rows in one transaction.
                self.session.commit()
            self._mark_disappeared(dataset, artifacts, started)
            self._refresh_health(dataset, started, spec=spec, capture_ok=run.ingest_failed == 0)
            run.completed_at = datetime.now(timezone.utc)
            run.duration_ms = int((time.perf_counter() - t0) * 1000)
            run.status = "completed" if run.ingest_failed == 0 else "completed_with_errors"
            if any(status == "failed" for status in quality_statuses):
                run.quality_result = "failed"
            elif any(status == "warning" for status in quality_statuses):
                run.quality_result = "warning"
            else:
                run.quality_result = "passed"
            self.session.flush()
            return run
        except Exception as exc:
            run.status = "failed"
            run.failure_message = str(exc)
            run.completed_at = datetime.now(timezone.utc)
            run.duration_ms = int((time.perf_counter() - t0) * 1000)
            self.session.flush()
            if isinstance(exc, AskBhaloError):
                raise
            raise SourceUnavailableError(str(exc)) from exc

    def _discover(
        self,
        spec: dict,
        *,
        current: bool,
        local_path: str | None,
        listing_html: str | None,
    ) -> list[ListedArtifact]:
        if local_path:
            path = Path(local_path)
            if path.is_dir():
                items = []
                for file in sorted(path.glob("*.xml")):
                    parsed = parse_publisher_filename(file.name)
                    if parsed is None:
                        parsed = ListedArtifact(
                            filename=file.name,
                            url=file.resolve().as_uri(),
                            prefix="LOCAL",
                            ext="xml",
                            datestamp=None,
                            hour_ending=None,
                            publisher_version=None,
                            filename_stem=file.stem,
                            artifact_kind="LOCAL",
                            is_current_pointer=False,
                        )
                    items.append(
                        ListedArtifact(**{**parsed.__dict__, "url": str(file)})
                    )
                return items
            parsed = parse_publisher_filename(path.name) or ListedArtifact(
                filename=path.name,
                url=str(path),
                prefix="LOCAL",
                ext="xml",
                datestamp=None,
                hour_ending=None,
                publisher_version=None,
                filename_stem=path.stem,
                artifact_kind="LOCAL",
                is_current_pointer=False,
            )
            return [ListedArtifact(**{**parsed.__dict__, "url": str(path)})]

        html = listing_html
        if html is None:
            html = self._http_get_text(spec["listing_url"])
        listed = parse_report_directory(html, spec["listing_url"])
        return xml_artifacts(listed, current_only=current)

    def _capture_artifact(self, spec: dict, dataset: SourceDataset, run: CaptureRun, item: ListedArtifact) -> str:
        started = datetime.now(timezone.utc)
        ingestion = SourceIngestion(
            source_dataset_id=dataset.id,
            started_at=started,
            status="started",
            mode=run.mode,
            pipeline_version=self.settings.pipeline_version,
            capture_run_id=run.id,
            created_at=started,
            source_file_name=item.filename,
            source_url=item.url,
        )
        self.session.add(ingestion)
        self.session.flush()
        try:
            payload, retrieved_at = self._read_payload(item)
            content_hash = sha256_hex(payload)
            ingestion.content_hash = content_hash
            ingestion.file_size_bytes = len(payload)

            existing_version = self.session.scalar(
                select(SourceReportVersion).where(
                    SourceReportVersion.source_dataset_id == dataset.id,
                    SourceReportVersion.source_file_name == item.filename,
                    SourceReportVersion.content_hash == content_hash,
                )
            )
            if existing_version:
                existing_version.last_seen_publicly_at = retrieved_at
                ingestion.status = "skipped_duplicate"
                ingestion.duplicate_of_artifact = True
                ingestion.completed_at = datetime.now(timezone.utc)
                ingestion.source_records_discovered = 1
                ingestion.source_records_unchanged = 1
                run.known_files += 1
                self.session.flush()
                return "skipped"

            prior_same_name = self.session.scalar(
                select(SourceReportVersion).where(
                    SourceReportVersion.source_dataset_id == dataset.id,
                    SourceReportVersion.source_file_name == item.filename,
                )
            )
            if prior_same_name:
                run.changed_files += 1
            else:
                run.new_files += 1

            artifact = self._store_raw(spec, dataset, ingestion, item, payload, content_hash, retrieved_at)
            if ingestion.duplicate_of_artifact is not True:
                run.raw_artifacts_stored += 1
            parsed = parse_totals_xml(payload)
            version = self._persist_version(
                dataset, run, ingestion, artifact, item, parsed, content_hash, retrieved_at
            )
            frame = self._frame_for(spec, parsed)
            ingestion.source_records_discovered = frame.height
            ingestion.source_records_parsed = frame.height
            ingestion.records_parsed = frame.height
            quality_status = self._run_quality(spec, dataset, ingestion, frame, retrieved_at)
            if quality_status == "failed":
                ingestion.status = "quality_failed"
                ingestion.quality_origin = "BHALO"
                ingestion.source_records_quality_rejected = frame.height
                run.ingest_failed += 1
                ingestion.completed_at = datetime.now(timezone.utc)
                self.session.flush()
                return "failed"

            self._relink_supersession(dataset, version)
            published = self._publish(spec, dataset, ingestion, version, parsed, frame, retrieved_at)
            ingestion.source_records_standardized = frame.height
            ingestion.source_records_published = published
            ingestion.records_published = published
            ingestion.status = "completed"
            ingestion.completeness_state = "COMPLETE" if spec["kind"] == "forecast" else "EXPECTED_PARTIAL"
            ingestion.quality_origin = "BHALO"
            ingestion.completed_at = datetime.now(timezone.utc)
            run.ingest_success += 1
            if spec["kind"] == "forecast":
                self._align_forecasts(spec, version)
            dataset.productization_status = "productized"
            dataset.first_captured_at = dataset.first_captured_at or retrieved_at
            dataset.last_seen_publicly_at = retrieved_at
            self.session.flush()
            return quality_status
        except Exception as exc:
            ingestion.status = "failed"
            ingestion.error_message = str(exc)
            ingestion.completed_at = datetime.now(timezone.utc)
            run.ingest_failed += 1
            logger.exception("ephemeral_artifact_failed", filename=item.filename)
            self.session.flush()
            return "failed"

    def _read_payload(self, item: ListedArtifact) -> tuple[bytes, datetime]:
        retrieved_at = datetime.now(timezone.utc)
        url = item.url
        if url.startswith("http://") or url.startswith("https://"):
            return self._http_get_bytes(url), retrieved_at
        path = Path(url)
        if not path.is_file():
            raise SourceUnavailableError(f"Local totals file not found: {path}")
        return path.read_bytes(), retrieved_at

    def _store_raw(self, spec, dataset, ingestion, item, payload, content_hash, retrieved_at) -> RawArtifact:
        artifact, state = get_or_create_raw_artifact(
            self.session,
            storage=self.storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=content_hash,
            payload=payload,
            filename=item.filename,
            source_url=item.url,
            content_type="application/xml",
            storage_prefix=spec["storage_prefix"],
            retrieved_at=retrieved_at,
        )
        ingestion.raw_storage_path = artifact.storage_path
        ingestion.duplicate_of_artifact = state != "CREATED"
        return artifact

    def _persist_version(self, dataset, run, ingestion, artifact, item, parsed, content_hash, retrieved_at):
        relationship = "PUBLISHER_REVISION" if item.publisher_version is not None and parsed.report_kind == "DAY_AHEAD" else "FORECAST_RUN"
        version = SourceReportVersion(
            source_dataset_id=dataset.id,
            source_ingestion_id=ingestion.id,
            capture_run_id=run.id,
            raw_artifact_id=artifact.id,
            source_file_name=item.filename,
            source_url=item.url,
            filename_stem=item.filename_stem,
            source_report_date=parsed.delivery_date,
            filename_hour_ending=item.hour_ending,
            report_created_at=parsed.created_at,
            publisher_version=item.publisher_version,
            content_hash=content_hash,
            is_latest_known_version=False,
            version_relationship=relationship,
            artifact_kind=item.artifact_kind,
            discovered_at=retrieved_at,
            retrieved_at=retrieved_at,
            first_captured_at=retrieved_at,
            last_seen_publicly_at=retrieved_at,
            created_at=retrieved_at,
        )
        self.session.add(version)
        self.session.flush()
        return version

    def _relink_supersession(self, dataset: SourceDataset, version: SourceReportVersion) -> None:
        """Latest = most recent report_created_at, then retrieved_at. Filename _vN is not assumed later."""
        siblings = self.session.scalars(
            select(SourceReportVersion)
            .where(
                SourceReportVersion.source_dataset_id == dataset.id,
                SourceReportVersion.filename_stem == version.filename_stem,
            )
            .order_by(SourceReportVersion.report_created_at.asc().nulls_first(), SourceReportVersion.retrieved_at.asc())
        ).all()
        previous = None
        for row in siblings:
            row.supersedes_version_id = previous.id if previous else None
            row.is_latest_known_version = False
            previous = row
        if siblings:
            siblings[-1].is_latest_known_version = True
        self.session.flush()

    def _frame_for(self, spec: dict, parsed: ParsedTotalsReport) -> pl.DataFrame:
        rows = parsed.hours if spec["kind"] == "forecast" else parsed.intervals
        if not rows:
            return pl.DataFrame()
        cleaned = []
        for row in rows:
            item = {key: value for key, value in row.items() if key != "quantities"}
            cleaned.append(item)
        return pl.DataFrame(cleaned)

    def _run_quality(self, spec, dataset, ingestion, frame: pl.DataFrame, retrieved_at: datetime) -> str:
        rules = forecast_quality_rules() if spec["kind"] == "forecast" else realtime_quality_rules()
        engine = QualityEngine(rules)
        ctx = QualityContext(
            frame=frame,
            target_dataset=dataset.slug,
            mode=ingestion.mode,
            freshness_target_hours=self.settings.freshness_target_hours,
            now=retrieved_at,
            source_dataset_id=str(dataset.id),
            source_ingestion_id=str(ingestion.id),
            geography_id=self.settings.geography_bhalo_id,
            metric_slugs=[spec["metric_slug"]],
        )
        results = engine.run(ctx)
        for item in results:
            self.session.add(
                QualityRuleResult(
                    source_ingestion_id=ingestion.id,
                    rule_id=item.rule_id,
                    rule_name=item.rule_name,
                    dimension=item.dimension,
                    severity=item.severity,
                    description=item.description,
                    target_dataset=item.target_dataset,
                    threshold=item.threshold,
                    result=item.result,
                    observed_value=item.observed_value,
                    message=item.message,
                    details=item.details,
                    executed_at=item.executed_at,
                )
            )
        if QualityEngine.has_critical_failure(results):
            return "failed"
        return QualityEngine.overall_status(results)

    def _publish(self, spec, dataset, ingestion, version, parsed: ParsedTotalsReport, frame, now) -> int:
        geo = self.session.scalar(select(Geography).where(Geography.bhalo_id == self.settings.geography_bhalo_id))
        product = self.session.scalar(
            select(DataProduct).where(DataProduct.slug == self.settings.product_slug)
        )
        if geo is None or product is None:
            raise RuntimeError("Geography or data product is not seeded.")
        if spec["kind"] == "forecast":
            return self._publish_forecast(spec, dataset, ingestion, version, parsed, geo, product, now)
        return self._publish_realtime(spec, dataset, ingestion, version, parsed, geo, product, now)

    def _publish_forecast(self, spec, dataset, ingestion, version, parsed, geo, product, now) -> int:
        metric = self.session.scalar(select(Metric).where(Metric.slug == spec["metric_slug"]))
        if metric is None:
            raise RuntimeError(f"Metric {spec['metric_slug']} is not registered.")
        std_rows = []
        forecast_rows = []
        for row in parsed.hours:
            load = row.get("total_load_mw")
            if load is None:
                continue
            horizon_min, horizon_hours = forecast_horizon(parsed.created_at, row["interval_start_local"])
            std_rows.append(
                {
                    "source_dataset_id": dataset.id,
                    "source_ingestion_id": ingestion.id,
                    "source_report_version_id": version.id,
                    "report_kind": spec["forecast_type"],
                    "market_date": row["market_date"],
                    "hour_ending": row["hour_ending"],
                    "report_created_at": parsed.created_at,
                    "interval_start_local": row["interval_start_local"],
                    "interval_end_local": row["interval_end_local"],
                    "total_energy_mw": row.get("total_energy_mw"),
                    "total_loss_mw": row.get("total_loss_mw"),
                    "total_load_mw": load,
                    "dispatchable_load_mw": row.get("dispatchable_load_mw"),
                    "total_10s_mw": row.get("total_10s_mw"),
                    "total_10n_mw": row.get("total_10n_mw"),
                    "total_30r_mw": row.get("total_30r_mw"),
                    "quantities": row.get("quantities"),
                    "source_record_reference": row["source_record_reference"],
                    "created_at": now,
                }
            )
            forecast_rows.append(
                {
                    "forecast_id": forecast_observation_id(
                        str(version.id), spec["metric_slug"], row["market_date"].isoformat(), row["hour_ending"]
                    ),
                    "source_dataset_id": dataset.id,
                    "source_report_version_id": version.id,
                    "source_ingestion_id": ingestion.id,
                    "geography_id": geo.id,
                    "metric_id": metric.id,
                    "forecast_type": spec["forecast_type"],
                    "forecast_issue_timestamp": parsed.created_at,
                    "target_market_date": row["market_date"],
                    "target_hour_ending": row["hour_ending"],
                    "target_interval_start": row["interval_start_local"],
                    "target_interval_end": row["interval_end_local"],
                    "forecast_horizon_minutes": horizon_min,
                    "forecast_horizon_hours": horizon_hours,
                    "forecast_value": load,
                    "unit": "MW",
                    "quality_status": "validated",
                    "data_product_version": product.version,
                    "created_at": now,
                }
            )
        if std_rows:
            self.session.execute(
                insert(StandardizedIesoTotalsHourly)
                .values(std_rows)
                .on_conflict_do_nothing(constraint="uq_std_ieso_totals_hourly_grain")
            )
        if forecast_rows:
            self.session.execute(
                insert(CuratedForecastObservation)
                .values(forecast_rows)
                .on_conflict_do_nothing(constraint="uq_cur_forecast_obs_grain")
            )
        return len(forecast_rows)

    def _publish_realtime(self, spec, dataset, ingestion, version, parsed, geo, product, now) -> int:
        std_rows = []
        curated = []
        for row in parsed.intervals:
            std_rows.append(
                {
                    "source_dataset_id": dataset.id,
                    "source_ingestion_id": ingestion.id,
                    "source_report_version_id": version.id,
                    "market_date": row["market_date"],
                    "hour_ending": row["hour_ending"],
                    "interval_number": row["interval_number"],
                    "report_created_at": parsed.created_at,
                    "interval_start_local": row["interval_start_local"],
                    "interval_end_local": row["interval_end_local"],
                    "ontario_demand_mw": row.get("ontario_demand_mw"),
                    "total_energy_mw": row.get("total_energy_mw"),
                    "total_loss_mw": row.get("total_loss_mw"),
                    "total_load_mw": row.get("total_load_mw"),
                    "dispatchable_load_mw": row.get("dispatchable_load_mw"),
                    "total_10s_mw": row.get("total_10s_mw"),
                    "total_10n_mw": row.get("total_10n_mw"),
                    "total_30r_mw": row.get("total_30r_mw"),
                    "flag": row.get("flag"),
                    "quantities": row.get("quantities"),
                    "source_record_reference": row["source_record_reference"],
                    "created_at": now,
                }
            )
            curated.append(
                {
                    "observation_id": realtime_observation_id(str(version.id), row["interval_number"]),
                    "geography_id": geo.id,
                    "source_dataset_id": dataset.id,
                    "source_report_version_id": version.id,
                    "source_ingestion_id": ingestion.id,
                    "market_date": row["market_date"],
                    "hour_ending": row["hour_ending"],
                    "interval_number": row["interval_number"],
                    "interval_start_local": row["interval_start_local"],
                    "interval_end_local": row["interval_end_local"],
                    "interval_start_utc": row["interval_start_utc"],
                    "interval_end_utc": row["interval_end_utc"],
                    "timezone": row["timezone"],
                    "ontario_demand_mw": row.get("ontario_demand_mw"),
                    "total_load_mw": row.get("total_load_mw"),
                    "total_energy_mw": row.get("total_energy_mw"),
                    "total_loss_mw": row.get("total_loss_mw"),
                    "flag": row.get("flag"),
                    "quality_status": "validated",
                    "data_product_version": product.version,
                    "is_latest_known_version": False,
                    "created_at": now,
                }
            )
        if std_rows:
            self.session.execute(
                insert(StandardizedIesoRealtimeInterval)
                .values(std_rows)
                .on_conflict_do_nothing(constraint="uq_std_ieso_realtime_interval_grain")
            )
        if curated:
            self.session.execute(
                insert(CuratedRealtimeInterval)
                .values(curated)
                .on_conflict_do_nothing(constraint="uq_cur_realtime_interval_grain")
            )
            latest = self.session.scalars(
                select(SourceReportVersion).where(
                    SourceReportVersion.source_dataset_id == dataset.id,
                    SourceReportVersion.filename_stem == version.filename_stem,
                )
            ).all()
            latest_ids = {row.id for row in latest if row.is_latest_known_version}
            for row in self.session.scalars(
                select(CuratedRealtimeInterval).where(
                    CuratedRealtimeInterval.source_report_version_id.in_([v.id for v in latest])
                )
            ).all():
                row.is_latest_known_version = row.source_report_version_id in latest_ids
            self.session.flush()
            from data_platform.canonical.demand_actual import materialize_demand_actual_hourly

            hours = {(row["market_date"], row["hour_ending"]) for row in curated}
            for market_date, hour_ending in hours:
                materialize_demand_actual_hourly(self.session, market_date=market_date, hour_ending=hour_ending)
        return len(curated)

    def _align_forecasts(self, spec, version: SourceReportVersion) -> None:
        forecast_metric = self.session.scalar(select(Metric).where(Metric.slug == spec["metric_slug"]))
        actual_metric = self.session.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
        if forecast_metric is None or actual_metric is None:
            return
        comparability = get_comparability(self.session, forecast_metric.id, actual_metric.id)
        status = comparability.comparability_status if comparability else "UNKNOWN"
        publishable = (
            error_is_publishable(comparability, forecast_metric.slug, actual_metric.slug)
            if comparability
            else False
        )
        forecasts = self.session.scalars(
            select(CuratedForecastObservation).where(
                CuratedForecastObservation.source_report_version_id == version.id
            )
        ).all()
        now = datetime.now(timezone.utc)
        rows = []
        for forecast in forecasts:
            actual = self.session.scalar(
                select(CuratedElectricityDemandHourly).where(
                    CuratedElectricityDemandHourly.geography_id == forecast.geography_id,
                    CuratedElectricityDemandHourly.market_date == forecast.target_market_date,
                    CuratedElectricityDemandHourly.hour_ending == forecast.target_hour_ending,
                )
            )
            signed = None
            absolute = None
            actual_value = None
            if actual is not None:
                actual_value = float(actual.ontario_demand_mw)
                if publishable:
                    signed = signed_error_mw(float(forecast.forecast_value), actual_value)
                    absolute = abs(signed)
            rows.append(
                {
                    "forecast_id": forecast.forecast_id,
                    "actual_observation_id": actual.observation_id if actual else None,
                    "geography_id": forecast.geography_id,
                    "target_market_date": forecast.target_market_date,
                    "target_hour_ending": forecast.target_hour_ending,
                    "time_convention": IESO_TIME_CONVENTION,
                    "forecast_metric_id": forecast.metric_id,
                    "actual_metric_id": actual_metric.id,
                    "comparability_status": status,
                    "forecast_value": float(forecast.forecast_value),
                    "actual_value": actual_value,
                    "signed_error_mw": signed,
                    "absolute_error_mw": absolute,
                    "error_publishable": publishable and actual is not None,
                    "created_at": now,
                }
            )
        if rows:
            self.session.execute(
                insert(ForecastActualAlignment)
                .values(rows)
                .on_conflict_do_nothing(constraint="uq_cur_forecast_alignment_forecast")
            )

    def _mark_disappeared(self, dataset: SourceDataset, artifacts: list[ListedArtifact], now: datetime) -> None:
        public_names = {item.filename for item in artifacts}
        if not public_names:
            return
        known = self.session.scalars(
            select(SourceReportVersion).where(SourceReportVersion.source_dataset_id == dataset.id)
        ).all()
        for row in known:
            if row.source_file_name in public_names:
                row.last_seen_publicly_at = now
            elif row.no_longer_in_public_window_at is None and row.last_seen_publicly_at is not None:
                row.no_longer_in_public_window_at = now

    def _refresh_health(
        self,
        dataset: SourceDataset,
        now: datetime,
        *,
        spec: dict | None = None,
        capture_ok: bool = True,
    ) -> None:
        product = self.session.scalar(select(DataProduct).where(DataProduct.slug == self.settings.product_slug))
        if product is None:
            return
        asset_slug = (spec or {}).get("asset_slug")
        if not asset_slug:
            slug = dataset.slug
            if "day_ahead" in slug:
                asset_slug = "energy_ontario_demand_forecast_dayahead_hourly"
            elif "pre_dispatch" in slug:
                asset_slug = "energy_ontario_demand_forecast_predispatch_hourly"
            elif "real_time" in slug:
                asset_slug = "energy_ontario_system_demand_realtime"
        if asset_slug:
            asset = self.session.scalar(
                select(CuratedAsset).where(
                    CuratedAsset.data_product_id == product.id,
                    CuratedAsset.slug == asset_slug,
                )
            )
            if asset is not None:
                asset.health_status = "healthy" if capture_ok else "degraded"
        health = assess_product(self.session, product)
        product.product_health = health.product_health
        if health.product_coverage:
            product.product_coverage = health.product_coverage
        persist_health_assessment(
            self.session,
            entity_type="DataProduct",
            entity_id=product.slug,
            health=health,
            assessed_at=now,
        )

    def _find_dataset(self, needles: Iterable[str]) -> SourceDataset:
        for row in self.session.scalars(select(SourceDataset)).all():
            blob = f"{row.slug} {row.name}".lower()
            if all(needle in blob for needle in needles):
                return row
        raise RuntimeError(
            f"IESO totals dataset matching {tuple(needles)} is not catalogued. Run `askbhalo catalog ieso`."
        )

    def _http_get_text(self, url: str) -> str:
        return self._http_get_bytes(url).decode("utf-8", errors="replace")

    def _http_get_bytes(self, url: str) -> bytes:
        client = self._client or httpx.Client(
            timeout=self.settings.http_timeout_seconds,
            headers={"User-Agent": self.settings.http_user_agent},
            follow_redirects=True,
        )
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = client.get(url)
                response.raise_for_status()
                return response.content
            except Exception as exc:
                last_exc = exc
                time.sleep(0.5 * (attempt + 1))
        raise SourceUnavailableError(f"Failed to retrieve {url}: {last_exc}") from last_exc


def run_ephemeral_ieso(session: Session, settings: Settings | None = None, *, current: bool = False) -> list[CaptureRun]:
    pipeline = EphemeralCapturePipeline(session, settings)
    mode_backfill = not current
    runs = []
    for key in ("ieso-dayahead", "ieso-predispatch", "ieso-realtime-totals"):
        runs.append(pipeline.run(key, current=current, backfill_window=mode_backfill))
    return runs
