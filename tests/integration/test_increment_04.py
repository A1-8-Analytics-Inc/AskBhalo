import pytest
from sqlalchemy import func, select

from data_platform.config import Settings
from data_platform.db import session_scope
from data_platform.ingestion.sources.oeb.catalog_parser import parse_oeb_detail, parse_oeb_inventory
from data_platform.ingestion.sources.oeb.catalog_service import persist_oeb_catalog
from data_platform.master_data.resolution import AMBIGUOUS, MATCHED, UNMATCHED, resolve_organization
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.models.catalog import DataProduct, Metric, ProductFamily
from data_platform.models.organization import (
    MetricCrossComparability,
    Organization,
    OrganizationAlias,
    OrganizationRelationship,
    ProductOpportunity,
    PublisherTransformation,
    RateClass,
    ServiceTerritory,
)
from data_platform.models.source import Publisher, SourceDataset
from tests.conftest import FIXTURES, isolated_database_url, read_fixture
from tests.integration.conftest import postgres_available

pytestmark = pytest.mark.integration


def _enrich_from_fixtures():
    inventory = parse_oeb_inventory(read_fixture("oeb_open_data.html").decode("utf-8"))
    details_dir = FIXTURES / "oeb_details"
    for item in inventory:
        path = details_dir / f"{item.detail_path}.html"
        if path.exists():
            parse_oeb_detail(path.read_text(encoding="utf-8"), item)
    return inventory


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_oeb_catalog_master_and_semantics():
    datasets = _enrich_from_fixtures()
    settings = Settings(database_url=isolated_database_url())
    with session_scope(settings) as session:
        seed_registry(session)
        publishers = session.scalars(select(Publisher).order_by(Publisher.slug)).all()
        assert [row.slug for row in publishers][:2] == ["ieso", "oeb"] or {row.slug for row in publishers} >= {"ieso", "oeb"}
        oeb = session.scalar(select(Publisher).where(Publisher.slug == "oeb"))
        assert oeb.organization_type == "energy_regulator"
        scan = persist_oeb_catalog(session, datasets, content_hash="oeb-test-1")
        assert scan.datasets_seen == len(datasets)
        assert scan.new_count == len(datasets)
        seed_semantic_layer(session)
        catalogued = session.scalars(select(SourceDataset).where(SourceDataset.publisher_id == oeb.id)).all()
        assert len(catalogued) == len(datasets)
        profiled = [row for row in catalogued if row.profiling_status == "profiled"]
        assert len(profiled) >= 4
        commercial = session.scalar(select(DataProduct).where(DataProduct.slug.like("%oeb%")))
        assert commercial is None
        demand = session.scalar(select(Metric).where(Metric.slug == "oeb_distributor_demand_kw"))
        ontario = session.scalar(select(Metric).where(Metric.slug == "ontario_electricity_demand"))
        assert demand is not None and ontario is not None
        assert demand.unit_symbol == "kW"
        assert ontario.unit_symbol == "MW"
        comp = session.scalar(
            select(MetricCrossComparability).where(
                MetricCrossComparability.left_metric_id == ontario.id,
                MetricCrossComparability.right_metric_id == demand.id,
            )
        )
        assert comp is not None
        assert comp.comparability_status != "EXACTLY_COMPARABLE"
        assert comp.transformation_certified is False
        family = session.scalar(select(ProductFamily).where(ProductFamily.slug == "ontario-utility-intelligence"))
        assert family is not None
        opp = session.scalar(
            select(ProductOpportunity).where(
                ProductOpportunity.planned_slug == "energy.ontario.electricity_distributor_intelligence"
            )
        )
        assert opp.status == "DISCOVERY"
        assert opp.commercial_exposed is False
        distributors = session.scalars(
            select(Organization).where(
                Organization.organization_type == "electricity_distributor",
                Organization.current_status == "ACTIVE",
            )
        ).all()
        assert len(distributors) == 53
        toronto = session.scalar(
            select(Organization).where(Organization.legal_name == "Toronto Hydro-Electric System Limited")
        )
        hit = resolve_organization(session, "Toronto Hydro-Electric System Limited", source_publisher="oeb")
        assert hit.status == MATCHED
        alias_hit = resolve_organization(session, "Toronto Hydro", source_publisher="oeb")
        assert alias_hit.status == MATCHED
        hist = resolve_organization(session, "PowerStream Inc.", source_publisher="oeb")
        assert hist.status == MATCHED
        unknown = resolve_organization(session, "Completely Unknown Utility Inc.", source_publisher="oeb")
        assert unknown.status == UNMATCHED
        rel = session.scalar(
            select(OrganizationRelationship).where(OrganizationRelationship.relationship_type == "MERGED_INTO")
        )
        assert rel is not None
        assert session.scalar(select(func.count()).select_from(RateClass)) >= 9
        assert session.scalar(select(func.count()).select_from(ServiceTerritory)) >= 2
        assert session.scalar(select(func.count()).select_from(PublisherTransformation)) >= 1
        second = persist_oeb_catalog(session, datasets, content_hash="oeb-test-2")
        assert second.new_count == 0


@pytest.mark.skipif(not postgres_available(), reason="PostgreSQL is not available")
def test_ambiguous_names_are_not_auto_matched():
    settings = Settings(database_url=isolated_database_url())
    with session_scope(settings) as session:
        seed_registry(session)
        seed_semantic_layer(session)
        from data_platform.models.organization import OrganizationAlias

        alectra = session.scalar(select(Organization).where(Organization.legal_name == "Alectra Utilities Corporation"))
        elexicon = session.scalar(select(Organization).where(Organization.legal_name == "Elexicon Energy Inc."))
        session.add(
            OrganizationAlias(
                organization_id=alectra.id,
                alias="Shared Dummy Utility",
                alias_type="SOURCE_VARIANT",
                source_publisher="oeb",
                confidence="low",
                status="active",
            )
        )
        session.add(
            OrganizationAlias(
                organization_id=elexicon.id,
                alias="Shared Dummy Utility",
                alias_type="SOURCE_VARIANT",
                source_publisher="oeb",
                confidence="low",
                status="active",
            )
        )
        session.flush()
        row = resolve_organization(session, "Shared Dummy Utility", source_publisher="test")
        assert row.status == AMBIGUOUS
