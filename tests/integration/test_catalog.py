import pytest
from sqlalchemy import func, select

from data_platform.config import Settings
from data_platform.db import session_scope
from data_platform.ingestion.sources.ieso.catalog_parser import parse_ieso_directory
from data_platform.ingestion.sources.ieso.catalog_service import persist_catalog
from data_platform.metadata.glossary import resolve_term
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.catalog import DataProduct, DataProductSource, Metric, ProductFamily
from data_platform.models.quality import MissingObservation
from data_platform.models.semantic import CuratedAsset, DataElement, SemanticEdge
from data_platform.models.source import SourceDataset
from data_platform.quality.health import apply_role_impact, assess_metric, assess_product, source_dependents
from tests.conftest import isolated_database_url, read_fixture
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_catalog_persist_change_detection_and_product_graph():
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    discovered = parse_ieso_directory(html)
    settings = Settings(database_url=isolated_database_url())
    with session_scope(settings) as session:
        seed_registry(session)
        first = persist_catalog(session, discovered, content_hash="test-scan-1")
        assert first.datasets_seen == len(discovered)
        catalogued = session.scalar(select(func.count()).select_from(SourceDataset))
        assert catalogued >= len(discovered)
        seed_semantic_layer(session)
        second = persist_catalog(session, discovered, content_hash="test-scan-2")
        assert second.new_count == 0
        product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
        assert product is not None
        assert product.composition_status == "composed"
        assert product.product_maturity == "BETA"
        assert product.product_coverage == "EXTENDED"
        assert product.product_health != "partial"
        sources = session.scalars(
            select(DataProductSource).where(DataProductSource.data_product_id == product.id)
        ).all()
        assert sources
        roles = {row.role for row in sources}
        assert "PRIMARY" in roles or "HISTORICAL" in roles
        hourly = next(row for row in sources if session.get(SourceDataset, row.source_dataset_id).slug == "hourly_ontario_market_demand")
        assert hourly.dependency_lifecycle == "ACTIVE"
        assert hourly.required_for_current_release is True
        primary = next((row for row in sources if row.role == "PRIMARY"), None)
        if primary is not None:
            assert primary.required_for_current_release is False
        related = [row for row in sources if row.relationship_kind == "RELATED"]
        assert related
        family = session.scalar(select(ProductFamily).where(ProductFamily.slug == "ontario-demand-consumption"))
        assert family is not None
        assert product.product_family_id == family.id
        assets = session.scalars(select(CuratedAsset).where(CuratedAsset.data_product_id == product.id)).all()
        assert len(assets) == 7
        assert {row.measurement_type for row in assets} >= {"ACTUAL", "FORECAST", "PRELIMINARY"}
        fields = session.scalars(select(DataElement)).all()
        assert {row.source_field_name for row in fields} >= {"Date", "Hour", "Ontario Demand", "Market Demand"}
        certified = session.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
        assert certified.certification_status == "certified"
        edge = session.scalar(
            select(SemanticEdge).where(
                SemanticEdge.relationship_type == "DATASET_HAS_FIELD",
                SemanticEdge.target_entity_id == "ontario_demand_mw",
            )
        )
        assert edge is not None
        hit = resolve_term(session, "FSA")
        assert hit is not None
        assert hit["preferred_term"] == "Forward Sortation Area"
        path = session.scalar(
            select(SemanticEdge).where(
                SemanticEdge.source_entity_type == "DataProduct",
                SemanticEdge.relationship_type == "PRODUCT_EXPOSES_METRIC",
                SemanticEdge.target_entity_id == "ontario_electricity_demand",
            )
        )
        assert path is not None
        quality_edge = session.scalar(
            select(SemanticEdge).where(SemanticEdge.relationship_type == "DATASET_HEALTH_AFFECTS_METRIC")
        )
        assert quality_edge is not None
        gap = session.scalar(
            select(MissingObservation).where(
                MissingObservation.hour_ending == 1,
            )
        )
        assert gap is not None
        assert gap.root_cause == "SOURCE_MISSING"
        health = assess_product(session, product)
        assert health.product_health in {"healthy", "degraded", "stale", "failed", "unknown"}
        assert health.product_health != "partial"
        assert health.product_maturity == "BETA"
        assert health.product_coverage == "EXTENDED"
        hist = session.scalar(select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand"))
        deps = source_dependents(session, hist)
        assert deps["dependent_products"]
        assert any(row["slug"] == "ontario_electricity_demand" for row in deps["dependent_metrics"])


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_product_and_metric_dependency_roles():
    html = read_fixture("ieso_data_directory.html").decode("utf-8")
    discovered = parse_ieso_directory(html)
    settings = Settings(database_url=isolated_database_url())
    with session_scope(settings) as session:
        seed_registry(session)
        persist_catalog(session, discovered, content_hash="dep-scan")
        seed_semantic_layer(session)
        session.flush()
        product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
        primary_like = session.scalar(select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand"))
        planned_primary = None
        for link in session.scalars(select(DataProductSource).where(DataProductSource.data_product_id == product.id)):
            dataset = session.get(SourceDataset, link.source_dataset_id)
            if dataset is None:
                continue
            if link.role == "PRIMARY" and link.dependency_lifecycle == "PLANNED":
                planned_primary = dataset
                dataset.source_health = "failed"
                break
        session.flush()
        if planned_primary is not None:
            planned_health = assess_product(session, product)
            assert planned_health.product_health != "failed"
        optional_failure = None
        for link in session.scalars(select(DataProductSource).where(DataProductSource.data_product_id == product.id)):
            dataset = session.get(SourceDataset, link.source_dataset_id)
            if dataset is None or dataset.slug == "hourly_ontario_market_demand":
                continue
            link.role = "OPTIONAL"
            link.dependency_lifecycle = "ACTIVE"
            link.required_for_current_release = False
            link.relationship_kind = "RELATED"
            optional_failure = dataset
            break
        assert optional_failure is not None
        assert primary_like is not None
        optional_failure.source_health = "failed"
        session.flush()
        health = assess_product(session, product)
        assert health.product_health != "failed"
        primary_like.source_health = "failed"
        asset = session.scalar(
            select(CuratedAsset).where(
                CuratedAsset.data_product_id == product.id,
                CuratedAsset.slug == "energy_ontario_system_demand_hourly",
            )
        )
        asset.health_status = "failed"
        session.flush()
        failed_health = assess_product(session, product)
        assert failed_health.product_health == "failed"
        metric = session.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
        metric_health = assess_metric(session, metric)
        assert metric_health["metric_health"] == "failed"
        assert apply_role_impact("failed", "supporting") == "healthy"
