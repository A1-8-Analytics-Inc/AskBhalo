"""Idempotent OEB RRR capture: catalog files, SHA reuse, republication versions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.canonical.oeb import persist_oeb_records, rematerialize_oeb_products
from data_platform.config import get_settings
from data_platform.hashing import sha256_hex
from data_platform.ingestion.raw_artifacts import CREATED, REUSED, get_or_create_raw_artifact
from data_platform.ingestion.retrieval import RetrievalError, bounded_http_get_bytes, classify_retrieval_failure
from data_platform.ingestion.sources.oeb.rrr_fields import RRR_TARGETS
from data_platform.ingestion.sources.oeb.rrr_identity import encode_oeb_url, publication_identity
from data_platform.ingestion.sources.oeb.rrr_xml import parse_oeb_access_xml
from data_platform.logging import get_logger
from data_platform.models.forecast import CaptureRun, SourceReportVersion
from data_platform.models.oeb import OebBackfillProgress, StandardizedOebRrrObservation
from data_platform.models.organization import DatasetFile
from data_platform.models.source import SourceDataset, SourceIngestion
from data_platform.storage import get_storage

logger = get_logger("oeb_capture")


@dataclass
class ListedOebFile:
    url: str
    filename: str
    role: str = "ARCHIVE"


class OebRrrCapturePipeline:
    def __init__(self, session: Session, settings=None):
        self.session = session
        self.settings = settings or get_settings()
        self.storage = get_storage(self.settings.raw_storage_path, self.settings.raw_storage_backend)

    def run(
        self,
        adapter_key: str,
        *,
        current: bool = False,
        backfill_window: bool = False,
        local_path: str | None = None,
        limit: int | None = None,
        retry_failed: bool = False,
    ) -> CaptureRun:
        spec = RRR_TARGETS[adapter_key]
        dataset = self.session.scalar(select(SourceDataset).where(SourceDataset.identity_key == spec["identity_key"]))
        if dataset is None:
            raise RuntimeError(f"OEB dataset not catalogued: {spec['identity_key']}")
        started = datetime.now(timezone.utc)
        mode = "retry-failed" if retry_failed else "current" if current else "file" if local_path else "backfill-window"
        run = CaptureRun(
            source_dataset_id=dataset.id,
            adapter_key=adapter_key,
            mode=mode,
            attempted_at=started,
            status="started",
            extra={"lifecycle": "RUNNING"},
            created_at=started,
        )
        self.session.add(run)
        self.session.flush()
        files = self._list_files(spec, dataset, current=current, backfill_window=backfill_window, local_path=local_path, retry_failed=retry_failed)
        if limit:
            files = files[:limit]
        run.files_discovered = len(files)
        try:
            for item in files:
                self._capture_file(spec, dataset, run, item)
                self.session.flush()
            rematerialize_oeb_products(self.session)
            run.status = "completed" if run.ingest_failed == 0 else "completed_with_errors"
            extra = dict(run.extra or {})
            extra["lifecycle"] = "SUCCEEDED" if run.ingest_failed == 0 else "PARTIAL"
            run.extra = extra
        except Exception as exc:
            run.status = "failed"
            run.failure_message = str(exc)[:2000]
            extra = dict(run.extra or {})
            extra["lifecycle"] = "FAILED_RECOVERABLE"
            run.extra = extra
            raise
        finally:
            run.completed_at = datetime.now(timezone.utc)
            run.duration_ms = int((run.completed_at - started).total_seconds() * 1000)
            self._save_progress(adapter_key, run)
            self.session.flush()
        return run

    def _list_files(self, spec, dataset, *, current, backfill_window, local_path, retry_failed) -> list[ListedOebFile]:
        if local_path:
            path = Path(local_path)
            items = [path] if path.is_file() else sorted(path.rglob("*.xml"))
            return [ListedOebFile(url=str(item), filename=item.name, role="LOCAL") for item in items]
        if retry_failed:
            failed = self.session.scalars(
                select(SourceIngestion).where(
                    SourceIngestion.source_dataset_id == dataset.id,
                    SourceIngestion.status.in_(["failed", "error"]),
                )
            ).all()
            return [
                ListedOebFile(url=row.source_url or "", filename=row.source_file_name or "unknown", role="RETRY")
                for row in failed
                if row.source_url
            ]
        rows = self.session.scalars(
            select(DatasetFile).where(DatasetFile.source_dataset_id == dataset.id).order_by(DatasetFile.file_role.desc())
        ).all()
        listed = [
            ListedOebFile(url=row.url, filename=publication_identity(row.url).source_file_identity, role=row.file_role)
            for row in rows
            if row.file_type == "xml" or row.url.lower().endswith(".xml")
        ]
        if current:
            listed = [item for item in listed if item.role.upper() == "CURRENT"] or listed[:1]
        return listed

    def _capture_file(self, spec, dataset, run: CaptureRun, item: ListedOebFile) -> None:
        identity = publication_identity(item.url)
        filename = identity.source_file_identity or item.filename
        started = datetime.now(timezone.utc)
        if self._complete_version(dataset.id, filename):
            run.known_files += 1
            logger.info("oeb_skip_complete", file=filename)
            return
        ingestion = SourceIngestion(
            source_dataset_id=dataset.id,
            started_at=started,
            status="started",
            mode=run.mode,
            pipeline_version=self.settings.pipeline_version,
            capture_run_id=run.id,
            created_at=started,
            source_file_name=filename,
            source_url=item.url,
        )
        self.session.add(ingestion)
        self.session.flush()
        try:
            payload, retrieved_at = self._read_payload(item)
            content_hash = sha256_hex(payload)
            ingestion.content_hash = content_hash
            ingestion.file_size_bytes = len(payload)
            existing = self.session.scalar(
                select(SourceReportVersion).where(
                    SourceReportVersion.source_dataset_id == dataset.id,
                    SourceReportVersion.source_file_name == filename,
                    SourceReportVersion.content_hash == content_hash,
                )
            )
            artifact, state = get_or_create_raw_artifact(
                self.session,
                storage=self.storage,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                content_hash=content_hash,
                payload=payload,
                filename=filename.replace("\\", "/").replace("/", "_"),
                source_url=item.url,
                content_type="application/xml",
                storage_prefix=spec["storage_prefix"],
                retrieved_at=retrieved_at,
            )
            ingestion.raw_storage_path = artifact.storage_path
            ingestion.duplicate_of_artifact = state == REUSED
            if state == CREATED:
                run.raw_artifacts_stored += 1
            else:
                run.known_files += 1
            if existing and self._complete_version(dataset.id, filename, existing.id):
                ingestion.status = "skipped_duplicate"
                ingestion.completed_at = datetime.now(timezone.utc)
                ingestion.source_records_unchanged = 1
                self.session.flush()
                return
            if existing is None:
                existing = SourceReportVersion(
                    source_dataset_id=dataset.id,
                    source_ingestion_id=ingestion.id,
                    capture_run_id=run.id,
                    raw_artifact_id=artifact.id,
                    source_file_name=filename,
                    source_url=item.url,
                    filename_stem=Path(filename).stem,
                    content_hash=content_hash,
                    version_relationship="REPUBLICATION",
                    artifact_kind="ANNUAL_RRR",
                    discovered_at=retrieved_at,
                    retrieved_at=retrieved_at,
                    first_captured_at=retrieved_at,
                    last_seen_publicly_at=retrieved_at,
                    created_at=retrieved_at,
                    publisher_version=identity.republication_sequence,
                    is_latest_known_version=False,
                )
                self.session.add(existing)
                self.session.flush()
                run.new_files += 1
            parsed = parse_oeb_access_xml(payload, source_url=item.url if item.role != "LOCAL" else filename)
            published = persist_oeb_records(
                self.session,
                spec=spec,
                dataset=dataset,
                ingestion=ingestion,
                version=existing,
                artifact=artifact,
                records=parsed.records,
            )
            ingestion.source_records_discovered = len(parsed.records)
            ingestion.source_records_parsed = len(parsed.records)
            ingestion.source_records_published = published
            ingestion.records_published = published
            ingestion.status = "completed"
            ingestion.completed_at = datetime.now(timezone.utc)
            run.ingest_success += 1
            dataset.productization_status = "productized"
            dataset.last_seen_publicly_at = retrieved_at
            dataset.first_captured_at = dataset.first_captured_at or retrieved_at
        except Exception as exc:
            logger.exception("oeb_capture_file_failed", file=filename)
            ingestion.status = "failed"
            ingestion.error_message = f"[{classify_retrieval_failure(exc)}] {exc}"[:2000]
            ingestion.completed_at = datetime.now(timezone.utc)
            ingestion.completeness_state = classify_retrieval_failure(exc)
            run.ingest_failed += 1

    def _complete_version(self, dataset_id, filename: str, version_id=None) -> bool:
        stmt = select(SourceReportVersion).where(
            SourceReportVersion.source_dataset_id == dataset_id,
            SourceReportVersion.source_file_name == filename,
        )
        if version_id is not None:
            stmt = select(SourceReportVersion).where(SourceReportVersion.id == version_id)
        version = self.session.scalar(stmt)
        if version is None:
            return False
        n = self.session.scalar(
            select(StandardizedOebRrrObservation.id)
            .where(StandardizedOebRrrObservation.source_report_version_id == version.id)
            .limit(1)
        )
        return n is not None

    def _read_payload(self, item: ListedOebFile) -> tuple[bytes, datetime]:
        retrieved_at = datetime.now(timezone.utc)
        if item.role == "LOCAL":
            return Path(item.url).read_bytes(), retrieved_at
        timeout = httpx.Timeout(self.settings.http_timeout_seconds, connect=20.0)
        with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": self.settings.http_user_agent}) as client:
            payload = bounded_http_get_bytes(client, encode_oeb_url(item.url))
        return payload, retrieved_at

    def _save_progress(self, adapter_key: str, run: CaptureRun) -> None:
        row = self.session.scalar(select(OebBackfillProgress).where(OebBackfillProgress.adapter_key == adapter_key))
        if row is None:
            row = OebBackfillProgress(adapter_key=adapter_key)
            self.session.add(row)
        row.files_discovered = run.files_discovered
        row.files_completed = run.ingest_success
        row.status = run.status
