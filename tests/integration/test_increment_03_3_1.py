from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from data_platform.db import session_scope
from data_platform.hashing import sha256_hex
from data_platform.ingestion.raw_artifacts import CREATED, REUSED, get_or_create_raw_artifact
from data_platform.models.forecast import SourceReportVersion
from data_platform.models.source import RawArtifact, SourceDataset, SourceIngestion
from data_platform.models.track_a import CuratedDemandForecastHourlyVintage
from data_platform.orchestration.track_a_capture import TrackACapturePipeline
from data_platform.storage import get_storage
from tests.conftest import read_fixture
from tests.integration.conftest import postgres_available
from tests.integration.test_increment_03_3 import _seed

pytestmark = pytest.mark.integration


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_duplicate_sha_reuses_raw_artifact_and_keeps_publication(tmp_path: Path):
    settings = _seed(tmp_path)
    adequacy_dir = tmp_path / "adequacy"
    adequacy_dir.mkdir()
    first_bytes = read_fixture("ieso_adequacy.xml")
    third_bytes = read_fixture("ieso_adequacy_v2.xml")
    (adequacy_dir / "PUB_Adequacy3_20260825.xml").write_bytes(first_bytes)
    (adequacy_dir / "PUB_Adequacy3_20260825_v12.xml").write_bytes(first_bytes)
    (adequacy_dir / "PUB_Adequacy3_20260826.xml").write_bytes(third_bytes)

    with session_scope(settings) as session:
        pipeline = TrackACapturePipeline(session, settings=settings)
        run = pipeline.run("ieso-adequacy", local_path=str(adequacy_dir))
        assert run.status == "completed"
        assert run.ingest_failed == 0
        assert run.ingest_success == 3
        extra = run.extra or {}
        assert extra.get("new_artifacts") == 2
        assert extra.get("reused_artifacts") == 1
        assert extra.get("new_report_versions") == 3
        assert extra.get("lifecycle") == "SUCCEEDED"
        shared_hash = sha256_hex(first_bytes)
        assert session.scalar(select(func.count()).where(RawArtifact.content_hash == shared_hash)) == 1
        versions = session.scalars(
            select(SourceReportVersion).where(SourceReportVersion.source_file_name.like("PUB_Adequacy3_%"))
        ).all()
        assert len(versions) == 3
        shared_versions = [row for row in versions if row.content_hash == shared_hash]
        assert len(shared_versions) == 2
        assert len({row.raw_artifact_id for row in shared_versions}) == 1
        assert {row.source_file_name for row in shared_versions} == {
            "PUB_Adequacy3_20260825.xml",
            "PUB_Adequacy3_20260825_v12.xml",
        }
        assert session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage)) == 6
        session.flush()


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_get_or_create_raw_artifact_savepoint_recovers_session(tmp_path: Path):
    settings = _seed(tmp_path)
    now = datetime.now(timezone.utc)
    payload = read_fixture("ieso_adequacy.xml")
    digest = sha256_hex(payload)
    with session_scope(settings) as session:
        dataset = session.scalars(select(SourceDataset)).first()
        ingestion = SourceIngestion(
            source_dataset_id=dataset.id,
            started_at=now,
            status="started",
            mode="file",
            pipeline_version=settings.pipeline_version,
            created_at=now,
            source_file_name="PUB_Adequacy3_20260825.xml",
            source_url="file://one",
        )
        session.add(ingestion)
        session.flush()
        storage = get_storage(settings.raw_storage_path)
        first, state = get_or_create_raw_artifact(
            session,
            storage=storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=digest,
            payload=payload,
            filename="PUB_Adequacy3_20260825.xml",
            source_url="file://one",
            content_type="application/xml",
            storage_prefix="raw/ieso/adequacy3",
            retrieved_at=now,
        )
        assert state == CREATED
        skipped_lookup = {"once": True}
        original_scalar = session.scalar

        def racing_scalar(statement, *args, **kwargs):
            if skipped_lookup["once"]:
                skipped_lookup["once"] = False
                return None
            return original_scalar(statement, *args, **kwargs)

        session.scalar = racing_scalar  # type: ignore[method-assign]
        reused, reused_state = get_or_create_raw_artifact(
            session,
            storage=storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=digest,
            payload=payload,
            filename="PUB_Adequacy3_20260825_v12.xml",
            source_url="file://two",
            content_type="application/xml",
            storage_prefix="raw/ieso/adequacy3",
            retrieved_at=now,
        )
        session.scalar = original_scalar  # type: ignore[method-assign]
        assert reused_state == REUSED
        assert reused.id == first.id
        other_payload = read_fixture("ieso_adequacy_v2.xml")
        other, other_state = get_or_create_raw_artifact(
            session,
            storage=storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=sha256_hex(other_payload),
            payload=other_payload,
            filename="PUB_Adequacy3_20260826.xml",
            source_url="file://three",
            content_type="application/xml",
            storage_prefix="raw/ieso/adequacy3",
            retrieved_at=now,
        )
        assert other_state == CREATED
        assert other.id != first.id
        session.flush()


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_nested_unique_violation_does_not_abort_outer_session(tmp_path: Path):
    settings = _seed(tmp_path)
    now = datetime.now(timezone.utc)
    payload = b"<Adequacy>one</Adequacy>"
    digest = sha256_hex(payload)
    with session_scope(settings) as session:
        dataset = session.scalars(select(SourceDataset)).first()
        ingestion = SourceIngestion(
            source_dataset_id=dataset.id,
            started_at=now,
            status="started",
            mode="file",
            pipeline_version=settings.pipeline_version,
            created_at=now,
            source_file_name="one.xml",
            source_url="file://one",
        )
        session.add(ingestion)
        session.flush()
        storage = get_storage(settings.raw_storage_path)
        first, _ = get_or_create_raw_artifact(
            session,
            storage=storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=digest,
            payload=payload,
            filename="one.xml",
            source_url="file://one",
            content_type="application/xml",
            storage_prefix="raw/ieso/adequacy3",
            retrieved_at=now,
        )
        pending = RawArtifact(
            source_dataset_id=dataset.id,
            content_hash=digest,
            storage_path="raw/duplicate.xml",
            file_size_bytes=len(payload),
            original_filename="two.xml",
            source_url="file://two",
            content_type="application/xml",
            first_seen_ingestion_id=ingestion.id,
            first_captured_at=now,
            last_seen_publicly_at=now,
            created_at=now,
        )
        with pytest.raises(IntegrityError):
            with session.begin_nested():
                session.add(pending)
                session.flush()
        if pending in session:
            session.expunge(pending)
        assert session.scalar(select(RawArtifact).where(RawArtifact.id == first.id)) is not None
        second_payload = b"<Adequacy>two</Adequacy>"
        second, state = get_or_create_raw_artifact(
            session,
            storage=storage,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            content_hash=sha256_hex(second_payload),
            payload=second_payload,
            filename="three.xml",
            source_url="file://three",
            content_type="application/xml",
            storage_prefix="raw/ieso/adequacy3",
            retrieved_at=now,
        )
        assert state == CREATED
        assert second.id != first.id


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_crash_resume_skips_committed_and_retries_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    settings = _seed(tmp_path)
    adequacy_dir = tmp_path / "adequacy"
    adequacy_dir.mkdir()
    (adequacy_dir / "PUB_Adequacy3_20260825.xml").write_bytes(read_fixture("ieso_adequacy.xml"))
    (adequacy_dir / "PUB_Adequacy3_20260825_v2.xml").write_bytes(read_fixture("ieso_adequacy_v2.xml"))
    (adequacy_dir / "PUB_Adequacy3_20260826.xml").write_bytes(read_fixture("ieso_adequacy_day11.xml"))

    calls = {"n": 0}
    original = TrackACapturePipeline._publish_with_version

    def boom(self, spec, dataset, ingestion, version, artifact, payload, retrieved_at):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("injected parser failure")
        return original(self, spec, dataset, ingestion, version, artifact, payload, retrieved_at)

    monkeypatch.setattr(TrackACapturePipeline, "_publish_with_version", boom)
    with session_scope(settings) as session:
        pipeline = TrackACapturePipeline(session, settings=settings)
        first = pipeline.run("ieso-adequacy", local_path=str(adequacy_dir))
        assert first.status == "completed_with_errors"
        assert (first.extra or {}).get("lifecycle") == "PARTIAL"
        assert first.ingest_success == 2
        assert first.ingest_failed == 1
        assert session.scalar(select(func.count()).select_from(SourceReportVersion)) == 2
        vintages_after_crash = session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage))
        artifacts_after_crash = session.scalar(select(func.count()).select_from(RawArtifact))

    monkeypatch.setattr(TrackACapturePipeline, "_publish_with_version", original)
    with session_scope(settings) as session:
        pipeline = TrackACapturePipeline(session, settings=settings)
        second = pipeline.run("ieso-adequacy", local_path=str(adequacy_dir))
        assert second.known_files == 2
        assert second.ingest_success == 1
        assert second.ingest_failed == 0
        assert second.status == "completed"
        assert session.scalar(select(func.count()).select_from(SourceReportVersion)) == 3
        assert session.scalar(select(func.count()).select_from(RawArtifact)) == artifacts_after_crash + 1
        assert session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage)) > vintages_after_crash
