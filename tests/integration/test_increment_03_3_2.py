from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select

from data_platform.commercial.track_a import certify_track_a_products
from data_platform.db import session_scope
from data_platform.ingestion.retrieval import SOURCE_UNAVAILABLE
from data_platform.models.canonical import ConsumerProduct
from data_platform.models.forecast import SourceReportVersion
from data_platform.models.source import SourceIngestion
from data_platform.orchestration.track_a_capture import TRACK_A_TARGETS, TrackACapturePipeline
from tests.conftest import read_fixture
from tests.integration.conftest import postgres_available
from tests.integration.test_increment_03_3 import _insert_complete_actual, _seed

pytestmark = pytest.mark.integration

PRODUCT_1 = "energy.ontario.average_demand_forecast_performance"


def _failed_ingestion(session, dataset, filename: str, url: str, started: datetime) -> SourceIngestion:
    row = SourceIngestion(
        source_dataset_id=dataset.id,
        started_at=started,
        status="failed",
        mode="backfill-window",
        pipeline_version="test",
        created_at=started,
        source_file_name=filename,
        source_url=url,
        error_message="[DNS_FAILURE] [Errno 11001] getaddrinfo failed",
        completeness_state="DNS_FAILURE",
        completed_at=started,
    )
    session.add(row)
    session.flush()
    return row


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_failed_only_adequacy_retry_recovers_without_rediscover(tmp_path: Path):
    settings = _seed(tmp_path)
    payload = read_fixture("ieso_adequacy.xml")
    recovered = tmp_path / "PUB_Adequacy3_20260825_v90.xml"
    recovered.write_bytes(payload)
    skipped_success = tmp_path / "PUB_Adequacy3_20260825.xml"
    skipped_success.write_bytes(payload)
    now = datetime.now(timezone.utc)
    with session_scope(settings) as session:
        pipeline = TrackACapturePipeline(session, settings=settings)
        first = pipeline.run("ieso-adequacy", local_path=str(skipped_success))
        assert first.ingest_success == 1
        dataset = pipeline._find_dataset(TRACK_A_TARGETS["ieso-adequacy"])
        missing = tmp_path / "PUB_Adequacy3_20260801_v1.xml"
        _failed_ingestion(session, dataset, missing.name, str(missing), now)
        _failed_ingestion(session, dataset, recovered.name, str(recovered), now + timedelta(seconds=1))
        versions_before = session.scalar(select(func.count()).select_from(SourceReportVersion))
        run = pipeline.run("ieso-adequacy", retry_failed=True, skip_preflight=True)
        extra = run.extra or {}
        assert extra.get("retry_failed") is True
        assert extra.get("failed_attempted") == 2
        assert extra.get("successfully_recovered") == 1
        failed = session.scalars(
            select(SourceIngestion).where(
                SourceIngestion.source_file_name == recovered.name,
                SourceIngestion.status == "failed",
            )
        ).all()
        resolved = session.scalars(
            select(SourceIngestion).where(
                SourceIngestion.source_file_name == recovered.name,
                SourceIngestion.status == "resolved",
            )
        ).all()
        assert not failed
        assert resolved
        assert session.scalar(select(func.count()).select_from(SourceReportVersion)) == versions_before + 1
        still = session.scalars(
            select(SourceIngestion).where(SourceIngestion.status == "failed")
        ).all()
        assert any(row.source_file_name == missing.name for row in still)


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_dns_preflight_prevents_mass_failure_storm(tmp_path: Path, monkeypatch):
    settings = _seed(tmp_path)
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        "data_platform.orchestration.track_a_capture.preflight_ieso_reports",
        lambda **_kwargs: {
            "ok": False,
            "status": SOURCE_UNAVAILABLE,
            "reason": "DNS_FAILURE",
            "detail": "[Errno 11001] getaddrinfo failed",
        },
    )
    with session_scope(settings) as session:
        pipeline = TrackACapturePipeline(session, settings=settings)
        dataset = pipeline._find_dataset(TRACK_A_TARGETS["ieso-adequacy"])
        for index in range(5):
            _failed_ingestion(
                session,
                dataset,
                f"PUB_Adequacy3_20260719_v{index}.xml",
                f"https://reports-public.ieso.ca/public/Adequacy3/PUB_Adequacy3_20260719_v{index}.xml",
                now,
            )
        failed_before = session.scalar(
            select(func.count()).select_from(SourceIngestion).where(SourceIngestion.status == "failed")
        )
        run = pipeline.run("ieso-adequacy", retry_failed=True)
        extra = run.extra or {}
        assert extra.get("preflight_status") == SOURCE_UNAVAILABLE
        assert extra.get("failed_attempted") == 0
        assert run.ingest_failed == 0
        assert session.scalar(
            select(func.count()).select_from(SourceIngestion).where(SourceIngestion.status == "failed")
        ) == failed_before


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_remaining_external_failures_do_not_disable_beta(tmp_path: Path):
    from datetime import date

    from data_platform.canonical.demand_forecast import relink_forecast_vintages
    from data_platform.models.track_a import CuratedDemandForecastHourlyVintage

    settings = _seed(tmp_path)
    adequacy = tmp_path / "PUB_Adequacy3_20260825.xml"
    adequacy.write_bytes(read_fixture("ieso_adequacy.xml"))
    now = datetime.now(timezone.utc)
    with session_scope(settings) as session:
        pipeline = TrackACapturePipeline(session, settings=settings)
        run = pipeline.run("ieso-adequacy", local_path=str(adequacy))
        assert run.ingest_success == 1
        relink_forecast_vintages(session, date(2026, 8, 25))
        assert session.scalar(select(func.count()).select_from(CuratedDemandForecastHourlyVintage)) >= 2
        _insert_complete_actual(session, date(2026, 8, 25), 1, 15100, 17950)
        _insert_complete_actual(session, date(2026, 8, 25), 2, 15000, 17750)
        session.flush()
        cert = certify_track_a_products(session)
        assert cert[PRODUCT_1] == "BETA"
        dataset = pipeline._find_dataset(TRACK_A_TARGETS["ieso-adequacy"])
        _failed_ingestion(session, dataset, "PUB_Adequacy3_20260719_v115.xml", "https://example.invalid/x.xml", now)
        again = certify_track_a_products(session)
        assert again[PRODUCT_1] == "BETA"
        row = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == PRODUCT_1))
        assert row.lifecycle == "BETA"
        assert session.scalar(
            select(func.count()).select_from(SourceIngestion).where(SourceIngestion.status == "failed")
        ) >= 1 
