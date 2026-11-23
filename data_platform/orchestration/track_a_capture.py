"""Track A IESO capture: Adequacy vintages, FSA ZIP, Industrial Load.

Reuses CaptureRun / RawArtifact / SourceReportVersion / SourceIngestion.
Does not capture Track B families (prices, generation, OR, interties, TRA, outages).
"""

from __future__ import annotations

import io
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from data_platform.canonical.demand_forecast import persist_adequacy_hours, relink_forecast_vintages
from data_platform.canonical.fsa_consumption import persist_fsa_rows
from data_platform.canonical.industrial_load import materialize_industrial_monthly, persist_industrial_hours
from data_platform.config import Settings, get_settings
from data_platform.exceptions import AskBhaloError, SourceUnavailableError
from data_platform.hashing import sha256_hex
from data_platform.ingestion.raw_artifacts import CREATED, REUSED, get_or_create_raw_artifact
from data_platform.ingestion.retrieval import (
    DNS_FAILURE,
    SOURCE_UNAVAILABLE,
    bounded_http_get_bytes,
    classify_retrieval_failure,
    preflight_ieso_reports,
)
from data_platform.ingestion.sources.ieso.adequacy_parser import parse_adequacy_xml
from data_platform.ingestion.sources.ieso.fsa_parser import iter_fsa_rows, profile_fsa_zip
from data_platform.ingestion.sources.ieso.ieso_report_listing import (
    ListedArtifact,
    parse_ieso_report_directory,
    parse_ieso_report_filename,
    select_artifacts,
)
from data_platform.ingestion.sources.ieso.industrial_parser import parse_industrial_xml
from data_platform.logging import get_logger
from data_platform.models.forecast import CaptureRun, SourceReportVersion
from data_platform.models.geography import Geography
from data_platform.models.source import RawArtifact, SourceDataset, SourceIngestion
from data_platform.models.track_a import TrackABackfillProgress
from data_platform.storage import get_storage

logger = get_logger("track_a_capture")

NEW_CONTENT = "NEW_CONTENT"
KNOWN_CONTENT = "KNOWN_CONTENT"
NEW_PUBLICATION_EXISTING_CONTENT = "NEW_PUBLICATION_EXISTING_CONTENT"
UNCHANGED = "UNCHANGED"
UPDATED = "UPDATED"
FAILED = "FAILED"

_STATUS_LIFECYCLE = {
    "started": "RUNNING",
    "completed": "SUCCEEDED",
    "completed_with_errors": "PARTIAL",
    "failed": "FAILED",
    "interrupted": "INTERRUPTED",
    "partial": "PARTIAL",
}

_EMPTY_COUNTERS = {
    "new_artifacts": 0,
    "reused_artifacts": 0,
    "new_report_versions": 0,
    "known_report_versions": 0,
    "parsed": 0,
    "published": 0,
    "failed": 0,
}

TRACK_A_TARGETS = {
    "ieso-adequacy": {
        "adapter_key": "ieso-adequacy",
        "needles": ("adequacy",),
        "url_needles": ("/public/adequacy3/",),
        "listing_url": "https://reports-public.ieso.ca/public/Adequacy3/",
        "prefix": "PUB_Adequacy3",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/adequacy3",
        "content_type": "application/xml",
        "kind": "adequacy",
    },
    "ieso-fsa": {
        "adapter_key": "ieso-fsa",
        "needles": ("hourly electricity consumption",),
        "url_needles": ("/public/hourlyconsumptionbyfsa/",),
        "listing_url": "https://reports-public.ieso.ca/public/HourlyConsumptionByFSA/",
        "prefix": "PUB_HourlyConsumptionByFSA",
        "extensions": ("zip",),
        "storage_prefix": "raw/ieso/hourly_consumption_by_fsa",
        "content_type": "application/zip",
        "kind": "fsa",
    },
    "ieso-industrial": {
        "adapter_key": "ieso-industrial",
        "needles": ("industrial load by sector",),
        "url_needles": ("/public/industrloadbysector/",),
        "listing_url": "https://reports-public.ieso.ca/public/IndustrLoadBySector/",
        "prefix": "PUB_IndustrLoadBySector",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/industrial_load_by_sector",
        "content_type": "application/xml",
        "kind": "industrial",
    },
}


class TrackACapturePipeline:
    TARGETS = TRACK_A_TARGETS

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
        recent_months: int | None = None,
        limit: int | None = None,
        retry_failed: bool = False,
        skip_preflight: bool = False,
    ) -> CaptureRun:
        if adapter_key not in self.TARGETS:
            raise ValueError(f"Unknown adapter '{adapter_key}'. Registered: {sorted(self.TARGETS)}")
        spec = self.TARGETS[adapter_key]
        dataset = self._find_dataset(spec)
        started = datetime.now(timezone.utc)
        if retry_failed:
            mode = "retry-failed"
        else:
            mode = "file" if local_path else ("current" if current else "backfill-window")
        extra = {
            "lifecycle": "RUNNING",
            **_EMPTY_COUNTERS,
            "successfully_recovered": 0,
            "still_failed": 0,
            "failures_by_reason": {},
        }
        if retry_failed:
            extra["retry_failed"] = True
        run = CaptureRun(
            source_dataset_id=dataset.id,
            adapter_key=adapter_key,
            mode=mode,
            attempted_at=started,
            status="started",
            extra=extra,
            created_at=started,
        )
        self.session.add(run)
        self.session.flush()
        self.session.commit()
        run_id = run.id
        dataset_id = dataset.id
        t0 = time.perf_counter()
        try:
            if retry_failed and not skip_preflight and not local_path:
                preflight = preflight_ieso_reports(client=self._client)
                extra = dict(run.extra or extra)
                extra["preflight"] = {k: v for k, v in preflight.items() if k != "bytes"}
                extra["preflight_status"] = preflight.get("status")
                extra["preflight_bytes"] = preflight.get("bytes")
                run.extra = extra
                self.session.commit()
                if not preflight.get("ok"):
                    extra["lifecycle"] = SOURCE_UNAVAILABLE
                    extra["stopped_reason"] = SOURCE_UNAVAILABLE
                    unresolved = self._unresolved_failed_artifacts(dataset)
                    extra["unresolved_remaining"] = len(unresolved)
                    extra["failed_attempted"] = 0
                    run.extra = extra
                    run.files_discovered = len(unresolved)
                    logger.warning(
                        "track_a_retry_preflight_blocked",
                        adapter=adapter_key,
                        reason=preflight.get("reason"),
                        remaining=len(unresolved),
                    )
                    self._mark_run(run, "completed", t0=t0)
                    self.session.commit()
                    return run
            if retry_failed:
                artifacts = self._unresolved_failed_artifacts(dataset)
            else:
                artifacts = self._discover(
                    spec,
                    current=current,
                    local_path=local_path,
                    listing_html=listing_html,
                    recent_months=recent_months,
                )
            if limit:
                artifacts = artifacts[: int(limit)]
            run.files_discovered = len(artifacts)
            run.versions_discovered = sum(1 for item in artifacts if item.publisher_version is not None)
            frontier = [item.datestamp.isoformat() for item in artifacts if item.datestamp]
            run.source_frontier = max(frontier) if frontier else ("current" if artifacts else None)
            extra = dict(run.extra or {})
            extra["failed_attempted"] = len(artifacts) if retry_failed else extra.get("failed_attempted", 0)
            run.extra = extra
            self.session.commit()
            abort_remaining = False
            for item in artifacts:
                if abort_remaining:
                    break
                try:
                    outcome = self._capture_artifact(spec, dataset, run, item)
                    if retry_failed and outcome == FAILED:
                        self._bump_extra(run, still_failed=1)
                        reason = (
                            self._last_failure_class(dataset, item.filename) or "UNKNOWN_RETRIEVAL_FAILURE"
                        )
                        self._count_failure_reason(run, reason)
                        if reason == DNS_FAILURE:
                            abort_remaining = True
                            extra = dict(run.extra or {})
                            extra["stopped_reason"] = SOURCE_UNAVAILABLE
                            extra["lifecycle"] = SOURCE_UNAVAILABLE
                            run.extra = extra
                    elif retry_failed:
                        self._resolve_failed_ingestions(dataset, item.filename)
                        self._bump_extra(run, successfully_recovered=1)
                    self.session.commit()
                except Exception as exc:
                    logger.exception("track_a_artifact_outer_failed", filename=item.filename)
                    try:
                        self.session.rollback()
                    except Exception:
                        pass
                    run = self.session.get(CaptureRun, run_id)
                    dataset = self.session.get(SourceDataset, dataset_id)
                    failure_class = classify_retrieval_failure(exc)
                    self._record_failed_ingestion(
                        spec,
                        dataset,
                        run,
                        item,
                        datetime.now(timezone.utc),
                        str(exc)[:2000],
                        failure_class=failure_class,
                    )
                    if retry_failed:
                        self._bump_extra(run, still_failed=1)
                        self._count_failure_reason(run, failure_class)
                        if failure_class == DNS_FAILURE:
                            abort_remaining = True
                            extra = dict(run.extra or {})
                            extra["stopped_reason"] = SOURCE_UNAVAILABLE
                            extra["lifecycle"] = SOURCE_UNAVAILABLE
                            run.extra = extra
                    self.session.commit()
                run = self.session.get(CaptureRun, run_id)
                dataset = self.session.get(SourceDataset, dataset_id)
            self._refresh_progress(spec, run, artifacts)
            status = "completed" if run.ingest_failed == 0 else "completed_with_errors"
            self._mark_run(run, status, t0=t0)
            self.session.commit()
            return run
        except Exception as exc:
            try:
                self.session.rollback()
            except Exception:
                pass
            run = self.session.get(CaptureRun, run_id)
            if run is not None:
                self._mark_run(run, "failed", error=str(exc)[:2000], t0=t0)
                self.session.commit()
            if isinstance(exc, AskBhaloError):
                raise
            raise SourceUnavailableError(str(exc)) from exc

    def _discover(self, spec, *, current, local_path, listing_html, recent_months) -> list[ListedArtifact]:
        if local_path:
            path = Path(local_path)
            files = sorted(path.glob(f"*.{spec['extensions'][0]}")) if path.is_dir() else [path]
            items = []
            for file in files:
                parsed = parse_ieso_report_filename(file.name) or ListedArtifact(
                    filename=file.name,
                    url=str(file),
                    prefix=spec["prefix"],
                    ext=file.suffix.lstrip(".").lower(),
                    datestamp=None,
                    hour_ending=None,
                    publisher_version=None,
                    filename_stem=file.stem,
                    artifact_kind="LOCAL",
                    is_current_pointer=False,
                )
                items.append(ListedArtifact(**{**parsed.__dict__, "url": str(file)}))
            return items
        html = listing_html or self._http_get_text(spec["listing_url"])
        listed = parse_ieso_report_directory(html, spec["listing_url"], prefix=spec["prefix"])
        selected = select_artifacts(listed, current_only=current, extensions=spec["extensions"])
        if spec["kind"] == "adequacy" and not current:
            dated = [item for item in selected if item.datestamp]
            dated.sort(key=lambda item: (item.datestamp, item.publisher_version or 0), reverse=True)
            pointers = [item for item in selected if item.is_current_pointer]
            selected = dated + pointers
        if spec["kind"] == "fsa" and not current:
            # Complete published months only. The unversioned current pointer is a
            # duplicate of the latest month and is too large/slow for Phase A.
            dated = [item for item in selected if item.datestamp and not item.is_current_pointer]
            dated.sort(key=lambda item: item.datestamp or datetime.min.date(), reverse=True)
            if recent_months:
                dated = dated[: int(recent_months)]
            selected = dated
        return selected

    def _already_captured(self, spec, dataset: SourceDataset, item: ListedArtifact) -> bool:
        """Skip dated files whose publication identity already parsed and published."""
        if item.is_current_pointer:
            return False
        version = self._version_for_filename(dataset, item.filename)
        if version is None:
            return False
        return self._publication_complete(version)

    def _version_for_filename(self, dataset: SourceDataset, filename: str, content_hash: str | None = None):
        stmt = select(SourceReportVersion).where(
            SourceReportVersion.source_dataset_id == dataset.id,
            SourceReportVersion.source_file_name == filename,
        )
        if content_hash:
            stmt = stmt.where(SourceReportVersion.content_hash == content_hash)
        return self.session.scalar(stmt.order_by(SourceReportVersion.retrieved_at.desc()).limit(1))

    def _publication_complete(self, version: SourceReportVersion) -> bool:
        if version.source_ingestion_id is None:
            return False
        ingestion = self.session.get(SourceIngestion, version.source_ingestion_id)
        return ingestion is not None and ingestion.status == "completed"

    def _unresolved_failed_artifacts(self, dataset: SourceDataset) -> list[ListedArtifact]:
        """Retry set from failed retrieval records only. No directory crawl."""
        completed_names = set(
            self.session.scalars(
                select(SourceReportVersion.source_file_name).where(
                    SourceReportVersion.source_dataset_id == dataset.id,
                    SourceReportVersion.source_file_name.is_not(None),
                )
            ).all()
        )
        failed = self.session.scalars(
            select(SourceIngestion)
            .where(
                SourceIngestion.source_dataset_id == dataset.id,
                SourceIngestion.status == "failed",
                SourceIngestion.source_file_name.is_not(None),
            )
            .order_by(SourceIngestion.started_at.desc())
        ).all()
        seen: set[str] = set()
        artifacts: list[ListedArtifact] = []
        for row in failed:
            filename = row.source_file_name
            if not filename:
                continue
            if filename in completed_names:
                row.status = "resolved"
                continue
            if filename in seen:
                continue
            seen.add(filename)
            parsed = parse_ieso_report_filename(filename)
            url = row.source_url or filename
            if parsed is None:
                artifacts.append(
                    ListedArtifact(
                        filename=filename,
                        url=url,
                        prefix="PUB_Adequacy3",
                        ext="xml",
                        datestamp=None,
                        hour_ending=None,
                        publisher_version=None,
                        filename_stem=filename.rsplit(".", 1)[0],
                        artifact_kind="RETRY",
                        is_current_pointer=False,
                    )
                )
            else:
                artifacts.append(ListedArtifact(**{**parsed.__dict__, "url": url}))
        self.session.flush()
        return artifacts

    def _resolve_failed_ingestions(self, dataset: SourceDataset, filename: str) -> int:
        rows = self.session.scalars(
            select(SourceIngestion).where(
                SourceIngestion.source_dataset_id == dataset.id,
                SourceIngestion.source_file_name == filename,
                SourceIngestion.status == "failed",
            )
        ).all()
        now = datetime.now(timezone.utc)
        for row in rows:
            row.status = "resolved"
            row.completed_at = row.completed_at or now
        self.session.flush()
        return len(rows)

    def _last_failure_class(self, dataset: SourceDataset, filename: str) -> str | None:
        row = self.session.scalar(
            select(SourceIngestion)
            .where(
                SourceIngestion.source_dataset_id == dataset.id,
                SourceIngestion.source_file_name == filename,
                SourceIngestion.status == "failed",
            )
            .order_by(SourceIngestion.started_at.desc())
            .limit(1)
        )
        if row is None:
            return None
        if row.completeness_state:
            return row.completeness_state
        message = row.error_message or ""
        if message.startswith("[") and "]" in message:
            return message[1 : message.index("]")]
        return classify_retrieval_failure(Exception(message))

    def _count_failure_reason(self, run: CaptureRun, reason: str) -> None:
        extra = dict(run.extra or {})
        by_reason = dict(extra.get("failures_by_reason") or {})
        by_reason[reason] = int(by_reason.get(reason) or 0) + 1
        extra["failures_by_reason"] = by_reason
        run.extra = extra

    def _capture_artifact(self, spec, dataset, run, item: ListedArtifact) -> str:
        if self._already_captured(spec, dataset, item):
            run.known_files += 1
            self._bump_extra(run, known_report_versions=1)
            logger.info("track_a_skip_known", adapter=spec["adapter_key"], filename=item.filename)
            return UNCHANGED
        started = datetime.now(timezone.utc)
        logger.info("track_a_capture_file", adapter=spec["adapter_key"], filename=item.filename)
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
            member_path = None
            if spec["kind"] == "fsa":
                member_path = profile_fsa_zip(payload).csv_member

            identity = self._version_for_filename(dataset, item.filename, content_hash)
            if identity is not None:
                if self._publication_complete(identity):
                    identity.last_seen_publicly_at = retrieved_at
                    ingestion.status = "skipped_duplicate"
                    ingestion.duplicate_of_artifact = True
                    ingestion.completed_at = datetime.now(timezone.utc)
                    ingestion.source_records_discovered = 1
                    ingestion.source_records_unchanged = 1
                    run.known_files += 1
                    self._bump_extra(run, known_report_versions=1, reused_artifacts=1)
                    self.session.flush()
                    return UNCHANGED
                artifact = (
                    self.session.get(RawArtifact, identity.raw_artifact_id)
                    if identity.raw_artifact_id
                    else None
                )
                if artifact is None:
                    artifact, _state = self._store_raw(
                        spec, dataset, ingestion, item, payload, content_hash, retrieved_at
                    )
                published = self._publish_with_version(
                    spec, dataset, ingestion, identity, artifact, payload, retrieved_at
                )
                self._complete_ingestion(ingestion, run, published, parsed=published)
                self._bump_extra(run, parsed=published, published=published)
                dataset.productization_status = "productized"
                dataset.last_seen_publicly_at = retrieved_at
                self.session.flush()
                return UPDATED

            artifact, artifact_state = self._store_raw(
                spec, dataset, ingestion, item, payload, content_hash, retrieved_at
            )
            if artifact_state == CREATED:
                run.raw_artifacts_stored += 1
                self._bump_extra(run, new_artifacts=1)
            else:
                ingestion.duplicate_of_artifact = True
                self._bump_extra(run, reused_artifacts=1)

            prior_same_name = self._version_for_filename(dataset, item.filename)
            if prior_same_name:
                run.changed_files += 1
                outcome = UPDATED
            elif artifact_state == REUSED:
                run.new_files += 1
                outcome = NEW_PUBLICATION_EXISTING_CONTENT
            else:
                run.new_files += 1
                outcome = NEW_CONTENT

            created_at, report_date, _ = self._publish(
                spec, dataset, ingestion, item, artifact, payload, content_hash, retrieved_at
            )
            version = self._persist_version(
                dataset,
                run,
                ingestion,
                artifact,
                item,
                created_at,
                report_date,
                content_hash,
                retrieved_at,
                member_path=member_path,
            )
            self._bump_extra(run, new_report_versions=1)
            published = self._publish_with_version(
                spec, dataset, ingestion, version, artifact, payload, retrieved_at
            )
            self._complete_ingestion(ingestion, run, published, parsed=published)
            self._bump_extra(run, parsed=published, published=published)
            dataset.productization_status = "productized"
            dataset.first_captured_at = dataset.first_captured_at or retrieved_at
            dataset.last_seen_publicly_at = retrieved_at
            self.session.flush()
            return outcome
        except Exception as exc:
            logger.exception("track_a_artifact_failed", filename=item.filename)
            run_id = run.id
            dataset_id = dataset.id
            self.session.rollback()
            run = self.session.get(CaptureRun, run_id)
            dataset = self.session.get(SourceDataset, dataset_id)
            failure_class = classify_retrieval_failure(exc)
            self._record_failed_ingestion(
                spec, dataset, run, item, started, str(exc)[:2000], failure_class=failure_class
            )
            return FAILED

    def _complete_ingestion(self, ingestion, run, published: int, *, parsed: int) -> None:
        ingestion.source_records_published = published
        ingestion.records_published = published
        ingestion.status = "completed"
        ingestion.completed_at = datetime.now(timezone.utc)
        run.ingest_success += 1

    def _record_failed_ingestion(
        self, spec, dataset, run, item, started, message: str, *, failure_class: str | None = None
    ) -> None:
        reason = failure_class or classify_retrieval_failure(Exception(message))
        failed = SourceIngestion(
            source_dataset_id=dataset.id,
            started_at=started,
            status="failed",
            mode=run.mode,
            pipeline_version=self.settings.pipeline_version,
            capture_run_id=run.id,
            created_at=datetime.now(timezone.utc),
            source_file_name=item.filename,
            source_url=item.url,
            error_message=f"[{reason}] {message}"[:2000],
            completeness_state=reason,
            completed_at=datetime.now(timezone.utc),
        )
        self.session.add(failed)
        run.ingest_failed += 1
        self._bump_extra(run, failed=1)
        self.session.flush()

    def _bump_extra(self, run: CaptureRun, **deltas) -> None:
        extra = dict(run.extra or {})
        extra.setdefault("lifecycle", _STATUS_LIFECYCLE.get(run.status, "RUNNING"))
        for key, value in deltas.items():
            extra[key] = int(extra.get(key) or 0) + int(value)
        run.extra = extra

    def _mark_run(self, run: CaptureRun, status: str, *, error: str | None = None, t0: float) -> None:
        run.status = status
        run.completed_at = datetime.now(timezone.utc)
        run.duration_ms = int((time.perf_counter() - t0) * 1000)
        if error:
            run.failure_message = error
        extra = dict(run.extra or {})
        extra["lifecycle"] = extra.get("stopped_reason") or _STATUS_LIFECYCLE.get(status, status.upper())
        if status == "interrupted":
            extra.setdefault("interruption_reason", extra.get("stopped_reason") or "SYSTEM_RESTART")
        extra["error_summary"] = error
        run.extra = extra
        self.session.flush()

    def _publish(self, spec, dataset, ingestion, item, artifact, payload, content_hash, retrieved_at):
        """Return created_at, report_date for version row. FSA publishes here; XML after version."""
        if spec["kind"] == "fsa":
            profile = profile_fsa_zip(payload)
            created_at = profile.created_at or retrieved_at
            report_date = item.datestamp
            return created_at, report_date, 0
        if spec["kind"] == "adequacy":
            parsed = parse_adequacy_xml(payload)
            return parsed.created_at, parsed.delivery_date, 0
        parsed = parse_industrial_xml(payload)
        report_date = item.datestamp
        return parsed.created_at, report_date, 0

    def _publish_with_version(self, spec, dataset, ingestion, version, artifact, payload, retrieved_at) -> int:
        geo = self.session.scalar(select(Geography).where(Geography.bhalo_id == self.settings.geography_bhalo_id))
        if geo is None:
            raise RuntimeError("Ontario geography is not seeded.")
        if spec["kind"] == "adequacy":
            parsed = parse_adequacy_xml(payload)
            count = persist_adequacy_hours(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                parsed=parsed,
                geography_id=geo.id,
            )
            relink_forecast_vintages(self.session, parsed.delivery_date)
            ingestion.source_records_discovered = len(parsed.hours)
            ingestion.source_records_parsed = len(parsed.hours)
            ingestion.source_records_standardized = count
            ingestion.records_parsed = len(parsed.hours)
            ingestion.completeness_state = "EXPECTED_PARTIAL"
            return count
        if spec["kind"] == "industrial":
            parsed = parse_industrial_xml(payload)
            count = persist_industrial_hours(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                hours=parsed.hours,
            )
            materialize_industrial_monthly(self.session, parsed.report_month)
            ingestion.source_records_discovered = len(parsed.hours)
            ingestion.source_records_parsed = len(parsed.hours)
            ingestion.source_records_standardized = count
            ingestion.records_parsed = len(parsed.hours)
            ingestion.completeness_state = "COMPLETE"
            return count
        # FSA: stream rows in batches after version exists
        batch: list[dict] = []
        published = 0
        discovered = 0
        for row in iter_fsa_rows(payload):
            discovered += 1
            batch.append(row)
            if len(batch) >= 4000:
                published += persist_fsa_rows(
                    self.session,
                    dataset_id=dataset.id,
                    ingestion_id=ingestion.id,
                    version_id=version.id,
                    raw_artifact_id=artifact.id,
                    rows=batch,
                )
                batch = []
                self.session.commit()
                if discovered % 20000 == 0:
                    logger.info(
                        "fsa_parse_progress",
                        filename=ingestion.source_file_name,
                        discovered=discovered,
                        published=published,
                    )
        if batch:
            published += persist_fsa_rows(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                rows=batch,
            )
        ingestion.source_records_discovered = discovered
        ingestion.source_records_parsed = discovered
        ingestion.source_records_standardized = published
        ingestion.records_parsed = discovered
        ingestion.completeness_state = "EXPECTED_SOURCE_LAG"
        return published

    def _persist_version(
        self,
        dataset,
        run,
        ingestion,
        artifact,
        item,
        created_at,
        report_date,
        content_hash,
        retrieved_at,
        member_path: str | None = None,
    ):
        existing = self._version_for_filename(dataset, item.filename, content_hash)
        if existing is not None:
            existing.last_seen_publicly_at = retrieved_at
            return existing
        source_url = item.url
        if member_path:
            source_url = f"{item.url}#{member_path}"
        version = SourceReportVersion(
            source_dataset_id=dataset.id,
            source_ingestion_id=ingestion.id,
            capture_run_id=run.id,
            raw_artifact_id=artifact.id,
            source_file_name=item.filename,
            source_url=source_url,
            filename_stem=item.filename_stem,
            source_report_date=report_date,
            filename_hour_ending=item.hour_ending,
            report_created_at=created_at,
            publisher_version=item.publisher_version,
            content_hash=content_hash,
            is_latest_known_version=False,
            version_relationship="FORECAST_RUN" if item.prefix == "PUB_Adequacy3" else "PUBLISHER_REVISION",
            artifact_kind=item.artifact_kind,
            discovered_at=retrieved_at,
            retrieved_at=retrieved_at,
            first_captured_at=retrieved_at,
            last_seen_publicly_at=retrieved_at,
            created_at=retrieved_at,
        )
        try:
            with self.session.begin_nested():
                self.session.add(version)
                self.session.flush()
        except IntegrityError:
            if version in self.session:
                self.session.expunge(version)
            existing = self._version_for_filename(dataset, item.filename, content_hash)
            if existing is None:
                raise
            existing.last_seen_publicly_at = retrieved_at
            return existing
        self._relink_supersession(dataset, version)
        return version

    def _relink_supersession(self, dataset: SourceDataset, version: SourceReportVersion) -> None:
        siblings = self.session.scalars(
            select(SourceReportVersion)
            .where(
                SourceReportVersion.source_dataset_id == dataset.id,
                SourceReportVersion.filename_stem == version.filename_stem,
            )
            .order_by(
                SourceReportVersion.report_created_at.asc().nulls_first(),
                SourceReportVersion.retrieved_at.asc(),
            )
        ).all()
        previous = None
        for row in siblings:
            row.supersedes_version_id = previous.id if previous else None
            row.is_latest_known_version = False
            previous = row
        if siblings:
            siblings[-1].is_latest_known_version = True
        self.session.flush()

    def _store_raw(self, spec, dataset, ingestion, item, payload, content_hash, retrieved_at):
        artifact, state = get_or_create_raw_artifact(
            self.session,
            storage=self.storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=content_hash,
            payload=payload,
            filename=item.filename,
            source_url=item.url,
            content_type=spec["content_type"],
            storage_prefix=spec["storage_prefix"],
            retrieved_at=retrieved_at,
        )
        ingestion.raw_storage_path = artifact.storage_path
        ingestion.duplicate_of_artifact = state == REUSED
        if spec["kind"] == "fsa":
            self._store_zip_members(spec, dataset, ingestion, item, payload, retrieved_at)
        return artifact, state

    def _store_zip_members(self, spec, dataset, ingestion, item, payload: bytes, retrieved_at) -> None:
        """Content-address extracted ZIP members without dropping ZIP parent lineage."""
        try:
            profile = profile_fsa_zip(payload)
        except Exception:
            return
        if not profile.csv_member:
            return
        try:
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                member_bytes = archive.read(profile.csv_member)
        except Exception:
            return
        member_name = Path(profile.csv_member).name
        get_or_create_raw_artifact(
            self.session,
            storage=self.storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=sha256_hex(member_bytes),
            payload=member_bytes,
            filename=member_name,
            source_url=f"{item.url}#{profile.csv_member}",
            content_type="text/csv",
            storage_prefix=f"{spec['storage_prefix']}/members",
            retrieved_at=retrieved_at,
        )

    def _refresh_progress(self, spec, run: CaptureRun, artifacts: list[ListedArtifact]) -> None:
        now = datetime.now(timezone.utc)
        periods = [item.datestamp.isoformat() for item in artifacts if item.datestamp]
        parsed = 0
        published = 0
        if spec["kind"] == "adequacy":
            from data_platform.models.track_a import CuratedDemandForecastHourlyVintage

            parsed = self.session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage)) or 0
            published = parsed
        elif spec["kind"] == "fsa":
            from data_platform.models.track_a import CuratedFsaSmallCustomerHourly

            parsed = self.session.scalar(select(func.count()).select_from(CuratedFsaSmallCustomerHourly)) or 0
            published = parsed
        else:
            from data_platform.models.track_a import CuratedIndustrialLoadSectorMonthly, StandardizedIesoIndustrialHourly

            parsed = self.session.scalar(select(func.count()).select_from(StandardizedIesoIndustrialHourly)) or 0
            published = self.session.scalar(select(func.count()).select_from(CuratedIndustrialLoadSectorMonthly)) or 0
        row = self.session.scalar(
            select(TrackABackfillProgress).where(TrackABackfillProgress.adapter_key == spec["adapter_key"])
        )
        payload = dict(
            adapter_key=spec["adapter_key"],
            files_discovered=run.files_discovered or 0,
            files_downloaded=run.raw_artifacts_stored or 0,
            files_known=run.known_files or 0,
            files_failed=run.ingest_failed or 0,
            files_parsed=run.ingest_success or 0,
            records_parsed=int(parsed),
            records_standardized=int(parsed),
            records_published=int(published),
            earliest_period=min(periods) if periods else None,
            latest_period=max(periods) if periods else None,
            remaining_periods=max((run.files_discovered or 0) - (run.ingest_success or 0) - (run.known_files or 0), 0),
            updated_at=now,
        )
        if row is None:
            self.session.add(TrackABackfillProgress(**payload))
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.session.flush()

    def _find_dataset(self, spec: dict) -> SourceDataset:
        needles: Iterable[str] = spec["needles"]
        url_needles = tuple(spec.get("url_needles") or ())
        for row in self.session.scalars(select(SourceDataset)).all():
            blob = f"{row.slug} {row.name} {row.public_report_base_url or ''} {row.canonical_source_name or ''}".lower()
            if url_needles and any(needle in blob for needle in url_needles):
                return row
            if all(needle in blob for needle in needles):
                return row
        raise RuntimeError(
            f"IESO dataset matching {tuple(needles)} is not catalogued. Run `python -m data_platform.cli catalog ieso`."
        )

    def _read_payload(self, item: ListedArtifact) -> tuple[bytes, datetime]:
        retrieved_at = datetime.now(timezone.utc)
        url = item.url
        if url.startswith("http://") or url.startswith("https://"):
            return self._http_get_bytes(url), retrieved_at
        path = Path(url)
        if not path.is_file():
            raise SourceUnavailableError(f"Local Track A file not found: {path}")
        return path.read_bytes(), retrieved_at

    def _http_get_text(self, url: str) -> str:
        return self._http_get_bytes(url).decode("utf-8", errors="replace")

    def _http_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                timeout=httpx.Timeout(600.0, connect=30.0),
                headers={"User-Agent": self.settings.http_user_agent},
                follow_redirects=True,
            )
        return self._client

    def _http_get_bytes(self, url: str) -> bytes:
        logger.info("track_a_http_get", url=url)
        return bounded_http_get_bytes(self._http_client(), url)
