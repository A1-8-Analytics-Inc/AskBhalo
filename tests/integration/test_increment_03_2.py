import pytest
from sqlalchemy import func, select

from data_platform.config import Settings
from data_platform.db import session_scope
from data_platform.governance.classifications import DERIVED, MODELLED, PUBLISHED
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.canonical import (
    CanonicalProduct,
    ConsumerProduct,
    ImplementationBacklogItem,
    MetricFormula,
    MetricSettlementCrosswalk,
    ProhibitedCalculation,
    SettlementEquation,
    SourceFieldMapping,
)
from data_platform.models.catalog import Metric
from data_platform.models.forecast import MetricComparability
from tests.conftest import isolated_database_url
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_increment_032_contracts_portfolio_and_deprecation():
    settings = Settings(database_url=isolated_database_url())
    with session_scope(settings) as session:
        seed_registry(session)
        seed_semantic_layer(session)
        products = session.scalars(select(CanonicalProduct).order_by(CanonicalProduct.code)).all()
        codes = [row.code for row in products]
        assert [f"C0{i}" for i in range(1, 10)] == [code for code in codes if code.startswith("C")]
        assert "O01" in codes
        assert all(row.commercial_exposed is False for row in products)
        consumers = session.scalars(select(ConsumerProduct)).all()
        assert len(consumers) == 37
        assert all(row.commercial_visible is True for row in consumers)
        assert all(row.commercial_exposed is True for row in consumers)
        assert all(row.data_available is False for row in consumers)
        assert all(row.api_available is False for row in consumers)
        assert all(row.download_available is False for row in consumers)
        contracted = [row for row in consumers if row.product_code < 27]
        track_b1 = [row for row in consumers if 27 <= row.product_code <= 30]
        oeb = [row for row in consumers if row.product_code >= 31]
        assert all(row.lifecycle == "DATA_CONTRACTED" for row in contracted)
        assert all(row.lifecycle in {"DATA_CONTRACTED", "DATA_BUILDING"} for row in track_b1)
        assert len(oeb) == 7
        assert all(row.lifecycle == "DATA_CONTRACTED" for row in oeb)
        assert session.scalar(select(func.count()).select_from(MetricFormula)) >= 10
        assert session.scalar(select(func.count()).select_from(SettlementEquation)) >= 4
        expired = session.scalar(select(SettlementEquation).where(SettlementEquation.status == "EXPIRED"))
        assert expired is not None
        assert expired.charge_type == "CMSC"
        assert session.scalar(select(func.count()).select_from(ProhibitedCalculation)) >= 7
        mapped = session.scalars(select(SourceFieldMapping)).all()
        assert any(row.verification_status == "VERIFIED" and row.source_field_name == "Ontario Demand" for row in mapped)
        assert any(row.verification_status == "REPORT_CONCEPT_ONLY" and row.source_field_name is None for row in mapped)
        assert all(not (row.verification_status == "VERIFIED" and not row.source_field_name) for row in mapped)
        modelled = session.scalars(select(Metric).where(Metric.classification == MODELLED)).all()
        assert all(row.certification_status not in {"published", "certified"} for row in modelled)
        error = session.scalar(select(Metric).where(Metric.slug == "forecast_error_mw"))
        assert error.lifecycle_status == "DEPRECATED"
        da = session.scalar(select(Metric).where(Metric.slug == "ieso_day_ahead_total_load"))
        actual = session.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
        assert da.classification == PUBLISHED
        comp = session.scalar(
            select(MetricComparability).where(
                MetricComparability.forecast_metric_id == da.id,
                MetricComparability.actual_metric_id == actual.id,
            )
        )
        assert "not" in (comp.rationale or "").lower()
        derived = session.scalar(select(Metric).where(Metric.slug == "actual_average_demand_mw"))
        assert derived.classification == DERIVED
        assert derived.formula_version
        cross = session.scalar(select(MetricSettlementCrosswalk).where(MetricSettlementCrosswalk.charge_type == "CT104"))
        assert cross.settlement_claim_allowed is False
        assert session.scalar(select(func.count()).select_from(ImplementationBacklogItem)) >= 1
        assert session.scalar(select(Metric).where(Metric.slug == "rt_hourly_average_price")).classification == DERIVED
        assert session.scalar(select(Metric).where(Metric.slug == "shortfall_mw")).ieso_published is True
