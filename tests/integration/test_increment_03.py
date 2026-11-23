from pathlib import Path

import pytest
from sqlalchemy import select

from data_platform.config import Settings
from data_platform.db import session_scope
from data_platform.forecast import error_is_publishable
from data_platform.ingestion.sources.ieso.catalog_parser import parse_ieso_directory
from data_platform.ingestion.sources.ieso.catalog_service import persist_catalog
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.catalog import DataProduct, Metric
from data_platform.models.forecast import (
    CuratedForecastObservation,
    CuratedRealtimeInterval,
    ForecastActualAlignment,
    MetricComparability,
    SourceReportVersion,
)
from data_platform.models.semantic import CuratedAsset
from data_platform.orchestration.ephemeral_capture import EphemeralCapturePipeline
from data_platform.quality.health import assess_product
from tests.conftest import isolated_database_url, read_fixture
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration


def _seed(tmp_path: Path) -> Settings:
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    discovered = parse_ieso_directory(html)
    with session_scope(settings) as session:
        seed_registry(session)
        persist_catalog(session, discovered, content_hash="inc03-test")
        seed_semantic_layer(session)
    return settings


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_dayahead_and_predispatch_capture_preserves_versions_and_runs(tmp_path: Path):
    settings = _seed(tmp_path)
    da_dir = tmp_path / "da"
    da_dir.mkdir()
    (da_dir / "PUB_DATotals_20260825.xml").write_bytes(read_fixture("ieso_da_totals.xml"))
    (da_dir / "PUB_DATotals_20260825_v1.xml").write_bytes(read_fixture("ieso_da_totals_v1.xml"))
    pd_dir = tmp_path / "pd"
    pd_dir.mkdir()
    (pd_dir / "PUB_PredispTotals_20260825.xml").write_bytes(read_fixture("ieso_pd_totals_run1.xml"))
    (pd_dir / "PUB_PredispTotals_20260825_v2.xml").write_bytes(read_fixture("ieso_pd_totals_run2.xml"))

    with session_scope(settings) as session:
        pipeline = EphemeralCapturePipeline(session, settings=settings)
        da_run = pipeline.run("ieso-dayahead", local_path=str(da_dir))
        pd_run = pipeline.run("ieso-predispatch", local_path=str(pd_dir))
        assert da_run.ingest_success == 2
        assert pd_run.ingest_success == 2
        versions = session.scalars(select(SourceReportVersion)).all()
        da_versions = [row for row in versions if "DATotals" in row.source_file_name]
        assert len(da_versions) == 2
        latest = [row for row in da_versions if row.is_latest_known_version]
        assert len(latest) == 1
        assert latest[0].source_file_name.endswith("_v1.xml")
        forecasts = session.scalars(select(CuratedForecastObservation)).all()
        da_he1 = [
            row
            for row in forecasts
            if row.forecast_type == "DAY_AHEAD" and row.target_hour_ending == 1
        ]
        assert len(da_he1) == 2
        pd_he12 = [
            row
            for row in forecasts
            if row.forecast_type == "PRE_DISPATCH" and row.target_hour_ending == 12
        ]
        assert len(pd_he12) == 2
        assert {float(row.forecast_value) for row in pd_he12} == {17600.0, 17710.0}
        assert all(row.forecast_horizon_hours is not None for row in forecasts)

        second = pipeline.run("ieso-dayahead", local_path=str(da_dir))
        assert second.known_files == 2
        assert second.new_files == 0

        product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
        health = assess_product(session, product)
        assert health.product_health != "partial"
        assert health.product_coverage == "EXTENDED"
        planned = [
            row
            for row in session.scalars(select(CuratedAsset).where(CuratedAsset.data_product_id == product.id)).all()
            if row.lifecycle == "PLANNED"
        ]
        assert planned
        assert health.product_coverage != "PARTIAL"

        comparability = session.scalars(select(MetricComparability)).all()
        assert comparability
        assert all(
            not error_is_publishable(row)
            or row.comparability_status in {"EXACTLY_COMPARABLE", "COMPARABLE_WITH_TRANSFORMATION"}
            for row in comparability
        )
        blocked = [
            row
            for row in comparability
            if row.comparability_status == "APPROXIMATELY_COMPARABLE"
        ]
        assert blocked
        alignments = session.scalars(select(ForecastActualAlignment)).all()
        assert alignments
        assert all(row.error_publishable is False for row in alignments)
        assert all(row.signed_error_mw is None for row in alignments)


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_realtime_capture_and_disappearance(tmp_path: Path):
    settings = _seed(tmp_path)
    rt_dir = tmp_path / "rt"
    rt_dir.mkdir()
    (rt_dir / "PUB_RealtimeTotals_2026082514.xml").write_bytes(read_fixture("ieso_rt_totals.xml"))
    extra = rt_dir / "PUB_RealtimeTotals_2026082513.xml"
    extra.write_bytes(read_fixture("ieso_rt_totals.xml").replace(b"DeliveryHour>14", b"DeliveryHour>13"))

    with session_scope(settings) as session:
        pipeline = EphemeralCapturePipeline(session, settings=settings)
        run = pipeline.run("ieso-realtime-totals", local_path=str(rt_dir))
        assert run.ingest_success >= 1
        intervals = session.scalars(select(CuratedRealtimeInterval)).all()
        assert intervals
        assert any(row.ontario_demand_mw is not None for row in intervals)
        assert any(float(row.total_load_mw) != float(row.ontario_demand_mw) for row in intervals if row.ontario_demand_mw and row.total_load_mw)

        extra.unlink()
        pipeline.run("ieso-realtime-totals", local_path=str(rt_dir))
        gone = session.scalar(
            select(SourceReportVersion).where(SourceReportVersion.source_file_name == "PUB_RealtimeTotals_2026082513.xml")
        )
        assert gone is not None
        assert gone.no_longer_in_public_window_at is not None


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_forecast_metrics_remain_draft_for_error(tmp_path: Path):
    settings = _seed(tmp_path)
    with session_scope(settings) as session:
        error = session.scalar(select(Metric).where(Metric.slug == "forecast_error_mw"))
        da = session.scalar(select(Metric).where(Metric.slug == "ieso_day_ahead_total_load"))
        assert error.certification_status == "draft"
        assert da.certification_status == "validated"
        actual = session.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
        comp = session.scalar(
            select(MetricComparability).where(
                MetricComparability.forecast_metric_id == da.id,
                MetricComparability.actual_metric_id == actual.id,
            )
        )
        assert comp.comparability_status == "APPROXIMATELY_COMPARABLE"
        assert error_is_publishable(comp) is False
