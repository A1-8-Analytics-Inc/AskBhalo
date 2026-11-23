from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select

from data_platform.config import Settings
from data_platform.db import session_scope
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.forecast import CaptureRun, SourceReportVersion
from data_platform.models.source import RawArtifact
from data_platform.models.track_b1 import (
    CuratedTransmissionOutageCapacityImpact,
    StandardizedIesoTxLimitInterface,
)
from data_platform.orchestration.orphaned_runs import finalize_orphaned_runs
from data_platform.orchestration.track_b1_capture import TrackB1CapturePipeline
from tests.conftest import isolated_database_url
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration


def _tx_xml(*, created: str, limit: int, comment: str, interface="Ontario-Michigan [MI]") -> bytes:
    return f"""<?xml version="1.0"?>
<Document xmlns="http://www.ieso.ca/schema">
  <DocHeader><CreatedAt>{created}</CreatedAt></DocHeader>
  <DocBody>
    <DateRangeStart>2026-08-01</DateRangeStart>
    <DateRangeEnd>2026-08-03</DateRangeEnd>
    <TransmissionFacilityData>
      <TransmissionFacility>Internal</TransmissionFacility>
      <InterfaceData>
        <InterfaceName>{interface}</InterfaceName>
        <IssueDate>{created}</IssueDate>
        <StartDate>2026-08-01T00:00:00</StartDate>
        <EndDate>2026-08-03T23:59:00</EndDate>
        <OperatingLimit>{limit}</OperatingLimit>
        <Comments>{comment}</Comments>
      </InterfaceData>
    </TransmissionFacilityData>
  </DocBody>
</Document>
""".encode("utf-8")


def _seed(tmp_path: Path) -> Settings:
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    with session_scope(settings) as session:
        seed_registry(session)
        seed_semantic_layer(session)
    return settings


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_system_restart_resumes_remaining_files_without_duplicates(tmp_path: Path):
    settings = _seed(tmp_path)
    source_dir = tmp_path / "d0_2"
    source_dir.mkdir()
    for day in range(1, 11):
        stamp = f"202608{day:02d}"
        (source_dir / f"PUB_TxLimitsOutage0to2Days_{stamp}.xml").write_bytes(
            _tx_xml(created=f"2026-08-{day:02d}T01:00:00", limit=900, comment="outage")
        )

    with session_scope(settings) as session:
        pipeline = TrackB1CapturePipeline(session, settings=settings)
        first = pipeline.run("ieso-tx-outage-d0-2", local_path=str(source_dir), limit=5)
        assert first.ingest_success == 5
        first.status = "interrupted"
        extra = dict(first.extra or {})
        extra["lifecycle"] = "PARTIAL"
        extra["interruption_reason"] = "SYSTEM_RESTART"
        first.extra = extra
        session.flush()

    with session_scope(settings) as session:
        pipeline = TrackB1CapturePipeline(session, settings=settings)
        second = pipeline.run("ieso-tx-outage-d0-2", local_path=str(source_dir))
        assert second.status == "completed"
        extra = second.extra or {}
        assert extra.get("known_report_versions") == 5
        assert second.ingest_success == 5
        assert session.scalar(select(func.count()).select_from(RawArtifact)) == 10
        assert session.scalar(select(func.count()).select_from(SourceReportVersion)) == 10
        assert session.scalar(select(func.count()).select_from(StandardizedIesoTxLimitInterface)) == 10


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_partial_canonical_resume_does_not_redownload(tmp_path: Path):
    settings = _seed(tmp_path)
    ais = tmp_path / "ais"
    outage = tmp_path / "outage"
    ais.mkdir()
    outage.mkdir()
    (ais / "PUB_TxLimitsAllInService0to34Days_20260801.xml").write_bytes(
        _tx_xml(created="2026-08-01T00:07:00", limit=1200, comment="All In Service")
    )
    (outage / "PUB_TxLimitsOutage0to2Days_20260801.xml").write_bytes(
        _tx_xml(created="2026-08-01T01:00:00", limit=900, comment="outage")
    )
    with session_scope(settings) as session:
        pipeline = TrackB1CapturePipeline(session, settings=settings)
        pipeline.run("ieso-tx-all-in-service", local_path=str(ais))
        pipeline.run("ieso-tx-outage-d0-2", local_path=str(outage))
        assert session.scalar(select(func.count()).select_from(CuratedTransmissionOutageCapacityImpact)) >= 1
        for row in session.scalars(select(CuratedTransmissionOutageCapacityImpact)):
            session.delete(row)
        session.flush()
        assert session.scalar(select(func.count()).select_from(CuratedTransmissionOutageCapacityImpact)) == 0
        artifacts_before = session.scalar(select(func.count()).select_from(RawArtifact))
        versions_before = session.scalar(select(func.count()).select_from(SourceReportVersion))
        std_before = session.scalar(select(func.count()).select_from(StandardizedIesoTxLimitInterface))

    with session_scope(settings) as session:
        pipeline = TrackB1CapturePipeline(session, settings=settings)
        run = pipeline.run("ieso-tx-outage-d0-2", local_path=str(outage))
        extra = run.extra or {}
        assert extra.get("new_artifacts", 0) == 0
        assert extra.get("known_report_versions", 0) >= 1
        assert session.scalar(select(func.count()).select_from(RawArtifact)) == artifacts_before
        assert session.scalar(select(func.count()).select_from(SourceReportVersion)) == versions_before
        assert session.scalar(select(func.count()).select_from(StandardizedIesoTxLimitInterface)) == std_before
        curated = session.scalar(select(func.count()).select_from(CuratedTransmissionOutageCapacityImpact))
        assert curated >= 1


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_partial_product_resume_reuses_canonical_rows(tmp_path: Path):
    settings = _seed(tmp_path)
    ais = tmp_path / "ais"
    outage = tmp_path / "outage"
    ais.mkdir()
    outage.mkdir()
    (ais / "PUB_TxLimitsAllInService0to34Days_20260802.xml").write_bytes(
        _tx_xml(created="2026-08-02T00:07:00", limit=1500, comment="All In Service")
    )
    (outage / "PUB_TxLimitsOutage0to2Days_20260802.xml").write_bytes(
        _tx_xml(created="2026-08-02T02:00:00", limit=1100, comment="outage")
    )
    with session_scope(settings) as session:
        pipeline = TrackB1CapturePipeline(session, settings=settings)
        pipeline.run("ieso-tx-all-in-service", local_path=str(ais))
        pipeline.run("ieso-tx-outage-d0-2", local_path=str(outage))
        std_count = session.scalar(select(func.count()).select_from(StandardizedIesoTxLimitInterface))
        for row in session.scalars(select(CuratedTransmissionOutageCapacityImpact)):
            session.delete(row)
        session.flush()

    with session_scope(settings) as session:
        pipeline = TrackB1CapturePipeline(session, settings=settings)
        pipeline.run("ieso-tx-all-in-service", local_path=str(ais))
        assert session.scalar(select(func.count()).select_from(StandardizedIesoTxLimitInterface)) == std_count
        row = session.scalar(select(CuratedTransmissionOutageCapacityImpact))
        assert row is not None
        assert float(row.all_in_service_limit_mw) == 1500
        assert float(row.outage_limit_mw) == 1100
        assert float(row.capacity_reduction_mw) == 400


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_orphaned_started_run_is_finalized_not_deleted(tmp_path: Path):
    settings = _seed(tmp_path)
    now = datetime.now(timezone.utc)
    with session_scope(settings) as session:
        from data_platform.models.source import SourceDataset

        dataset = session.scalars(select(SourceDataset)).first()
        run = CaptureRun(
            source_dataset_id=dataset.id,
            adapter_key="ieso-tx-outage-d0-2",
            mode="backfill-window",
            attempted_at=now,
            status="started",
            extra={"lifecycle": "RUNNING", "published": 12},
            ingest_success=3,
            known_files=2,
            created_at=now,
        )
        session.add(run)
        session.flush()
        run_id = run.id
        result = finalize_orphaned_runs(session, reason="SYSTEM_RESTART", live_processes=[])
        repaired = session.get(CaptureRun, run_id)
        assert repaired is not None
        assert repaired.status == "interrupted"
        assert repaired.extra["lifecycle"] == "PARTIAL"
        assert repaired.extra["interruption_reason"] == "SYSTEM_RESTART"
        assert repaired.ingest_success == 3
        assert len(result["repaired_capture_runs"]) == 1
