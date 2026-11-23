from pathlib import Path

import pytest
from sqlalchemy import select, text

from data_platform.config import Settings
from data_platform.db import session_scope
from data_platform.exceptions import QualityFailureError, UnexpectedSchemaError
from data_platform.metadata.seed import seed_registry
from data_platform.models.curated import CuratedElectricityDemandHourly
from data_platform.models.source import SourceIngestion
from data_platform.orchestration.pipeline import IngestionPipeline
from tests.conftest import isolated_database_url, read_fixture
from tests.integration.conftest import current_database_name, postgres_available

pytestmark = pytest.mark.integration


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_integration_uses_isolated_test_database(isolated_engine):
    assert isolated_engine is not None
    assert current_database_name(isolated_engine) == "askbhalo_test"


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_local_file_ingestion_publishes_curated(tmp_path: Path, isolated_engine):
    fixture = tmp_path / "valid.csv"
    fixture.write_bytes(read_fixture("ieso_demand_valid.csv"))
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    with session_scope(settings) as session:
        seed_registry(session)
        pipeline = IngestionPipeline(session, settings=settings)
        ingestion = pipeline.run("ieso-demand", local_path=str(fixture))
        assert ingestion.status in {"succeeded", "succeeded_duplicate"}
        assert ingestion.source_records_discovered == 48
        assert ingestion.source_records_parsed == 48
        assert ingestion.source_records_standardized == 48
        assert ingestion.source_records_quality_rejected == 0
        assert ingestion.source_records_published == 48
        assert session.scalar(select(CuratedElectricityDemandHourly).limit(1)) is not None
        assert session.execute(text("SELECT current_database()")).scalar_one() == "askbhalo_test"


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_negative_demand_quality_rejection_is_reconciled(tmp_path: Path):
    fixture = tmp_path / "neg.csv"
    fixture.write_bytes(read_fixture("ieso_demand_negative.csv"))
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    with session_scope(settings) as session:
        seed_registry(session)
        before_ids = {row.observation_id for row in session.scalars(select(CuratedElectricityDemandHourly)).all()}
        pipeline = IngestionPipeline(session, settings=settings)
        with pytest.raises(QualityFailureError):
            pipeline.run("ieso-demand", local_path=str(fixture))
        after_ids = {row.observation_id for row in session.scalars(select(CuratedElectricityDemandHourly)).all()}
        assert after_ids == before_ids
        failed = session.scalars(select(SourceIngestion).order_by(SourceIngestion.started_at.desc())).first()
        assert failed is not None
        assert failed.status == "quality_failed"
        assert failed.source_records_quality_rejected == failed.source_records_standardized
        assert failed.quality_origin == "SOURCE"


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_wrong_schema_does_not_publish(tmp_path: Path):
    fixture = tmp_path / "bad.csv"
    fixture.write_bytes(read_fixture("ieso_demand_wrong_schema.csv"))
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    with session_scope(settings) as session:
        seed_registry(session)
        pipeline = IngestionPipeline(session, settings=settings)
        with pytest.raises(UnexpectedSchemaError):
            pipeline.run("ieso-demand", local_path=str(fixture))


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_duplicate_observation_is_reconciled(tmp_path: Path):
    fixture = tmp_path / "dup.csv"
    fixture.write_bytes(read_fixture("ieso_demand_duplicates.csv"))
    settings = Settings(database_url=isolated_database_url(), raw_storage_path=tmp_path)
    with session_scope(settings) as session:
        seed_registry(session)
        pipeline = IngestionPipeline(session, settings=settings)
        with pytest.raises(QualityFailureError):
            pipeline.run("ieso-demand", local_path=str(fixture))
        failed = session.scalars(select(SourceIngestion).order_by(SourceIngestion.started_at.desc())).first()
        assert failed.source_records_duplicate >= 1
        assert failed.source_records_quality_rejected == failed.source_records_standardized
