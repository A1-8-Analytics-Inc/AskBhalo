from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.config import get_settings
from data_platform.lineage.service import seed_transformations
from data_platform.models.catalog import (
    DataProduct,
    DataProductGeography,
    DataProductMetric,
    DataProductSource,
    Metric,
)
from data_platform.models.geography import Geography
from data_platform.models.source import Publisher, SourceDataset


def _now():
    return datetime.now(timezone.utc)


def seed_registry(session: Session) -> None:
    settings = get_settings()
    now = _now()

    ieso = session.scalar(select(Publisher).where(Publisher.slug == "ieso"))
    if ieso is None:
        ieso = Publisher(
            slug="ieso",
            name="Independent Electricity System Operator",
            jurisdiction="ontario",
            organization_type="provincial_agency",
            homepage="https://www.ieso.ca",
            description=(
                "The Independent Electricity System Operator coordinates Ontario's electricity "
                "system, operates the wholesale market, and publishes authoritative power-system data."
            ),
            active=True,
        )
        session.add(ieso)
        session.flush()
    ieso.publisher_type = ieso.publisher_type or "system_operator"
    ieso.domain = ieso.domain or "Energy & Utilities"
    ieso.open_data_url = ieso.open_data_url or "https://www.ieso.ca/en/Power-Data/Data-Directory"
    ieso.status = "ACTIVE" if ieso.active else "INACTIVE"

    oeb = session.scalar(select(Publisher).where(Publisher.slug == "oeb"))
    if oeb is None:
        oeb = Publisher(
            slug="oeb",
            name="Ontario Energy Board",
            jurisdiction="ontario",
            organization_type="energy_regulator",
            publisher_type="energy_regulator",
            domain="Energy & Utilities",
            homepage="https://www.oeb.ca",
            open_data_url="https://www.oeb.ca/ontarios-energy-sector/open-data",
            status="ACTIVE",
            description=(
                "The Ontario Energy Board is the provincial energy regulator. It licences distributors, "
                "sets rates, and publishes RRR and other Open Data. Distinct from IESO, the Ministry of Energy, "
                "CER, NRCan, and the distributors themselves."
            ),
            active=True,
        )
        session.add(oeb)
        session.flush()
    else:
        oeb.publisher_type = "energy_regulator"
        oeb.domain = "Energy & Utilities"
        oeb.open_data_url = "https://www.oeb.ca/ontarios-energy-sector/open-data"
        oeb.status = "ACTIVE"
        oeb.organization_type = "energy_regulator"

    dataset = session.scalar(
        select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand")
    )
    if dataset is None:
        dataset = SourceDataset(
            publisher_id=ieso.id,
            slug="hourly_ontario_market_demand",
            name="Hourly Ontario and Market Demand",
            description=(
                "IESO public CSV report of hourly Ontario Demand and Market Demand, hour-ending "
                "1–24, from 2002 to present. Current-year file is updated daily."
            ),
            domain="energy",
            topic="electricity_demand",
            jurisdiction="ontario",
            geographic_coverage="Ontario",
            source_url="https://reports-public.ieso.ca/public/Demand/",
            access_method="http_get",
            source_format="csv",
            expected_frequency="daily",
            historical_start="2002-01-01",
            historical_end=None,
            licence_name="IESO public data",
            licence_url="https://www.ieso.ca/en/Power-Data/Data-Directory",
            authoritative_status="authoritative",
            ingestion_priority=10,
            active=True,
            reporting_frequency="hourly",
            expected_publication_delay_hours=24.0,
            expected_complete_after_hours=36.0,
            market_timezone="EST",
            reporting_calendar="ieso_hour_ending_1_24",
            partial_period_policy="expected_partial_after_source_frontier",
            historical_completeness_policy="flag_missing_closed_hours",
            source_health="unknown",
        )
        session.add(dataset)
        session.flush()
    else:
        dataset.reporting_frequency = dataset.reporting_frequency or "hourly"
        dataset.expected_publication_delay_hours = dataset.expected_publication_delay_hours or 24.0
        dataset.expected_complete_after_hours = dataset.expected_complete_after_hours or 36.0
        dataset.market_timezone = dataset.market_timezone or "EST"
        dataset.reporting_calendar = dataset.reporting_calendar or "ieso_hour_ending_1_24"
        dataset.partial_period_policy = dataset.partial_period_policy or "expected_partial_after_source_frontier"
        dataset.historical_completeness_policy = (
            dataset.historical_completeness_policy or "flag_missing_closed_hours"
        )

    canada = session.scalar(select(Geography).where(Geography.bhalo_id == "bhalo:geo:ca"))
    if canada is None:
        canada = Geography(
            bhalo_id="bhalo:geo:ca",
            slug="canada",
            name="Canada",
            geo_type="country",
            iso_code="CA",
            jurisdiction_code="CA",
            description="Sovereign state. Identifier scheme documented in docs/adr/ADR-006-geography-identifiers.md.",
            active=True,
        )
        session.add(canada)
        session.flush()

    ontario = session.scalar(select(Geography).where(Geography.bhalo_id == "bhalo:geo:ca:on"))
    if ontario is None:
        ontario = Geography(
            bhalo_id="bhalo:geo:ca:on",
            slug="ontario",
            name="Ontario",
            geo_type="province",
            iso_code="CA-ON",
            jurisdiction_code="CA-ON",
            parent_id=canada.id,
            description="Province of Canada. IESO electricity-demand observations resolve to this geography.",
            active=True,
        )
        session.add(ontario)
        session.flush()

    metrics = [
        {
            "slug": "ontario_electricity_demand",
            "display_name": "Ontario electricity demand",
            "description": (
                "Hourly Ontario Demand as published by IESO: energy withdrawn from the "
                "IESO-controlled grid to serve Ontario load, including transmission losses, "
                "excluding exports."
            ),
            "unit": "megawatt",
            "unit_symbol": "MW",
            "measure_type": "power",
            "aggregation_behavior": "average_or_peak_by_context",
            "frequency": "hourly",
            "domain": "energy",
            "methodology": (
                "Taken directly from the IESO 'Ontario Demand' column. Daily/monthly/annual "
                "average is the arithmetic mean of hourly MW. Peak is the maximum hourly MW. "
                "Energy-equivalent MWh is sum(hourly MW × 1 hour)."
            ),
            "source_definition": (
                "IESO Hourly Ontario and Market Demand report, column 'Ontario Demand'."
            ),
            "owner": "Ask Bhalo Data Products",
        },
        {
            "slug": "market_demand",
            "display_name": "Market demand",
            "description": (
                "Hourly Market Demand as published by IESO. Market Demand is Ontario Demand "
                "plus export schedules (energy leaving Ontario through the IESO-administered market)."
            ),
            "unit": "megawatt",
            "unit_symbol": "MW",
            "measure_type": "power",
            "aggregation_behavior": "average_or_peak_by_context",
            "frequency": "hourly",
            "domain": "energy",
            "methodology": (
                "Taken directly from the IESO 'Market Demand' column. Aggregation follows the "
                "same rules as Ontario electricity demand."
            ),
            "source_definition": (
                "IESO Hourly Ontario and Market Demand report, column 'Market Demand'."
            ),
            "owner": "Ask Bhalo Data Products",
        },
    ]
    metric_ids = []
    for spec in metrics:
        metric = session.scalar(select(Metric).where(Metric.slug == spec["slug"]))
        if metric is None:
            metric = Metric(**spec, active=True)
            session.add(metric)
            session.flush()
        else:
            for key, value in spec.items():
                setattr(metric, key, value)
        metric_ids.append(metric.id)

    product = session.scalar(select(DataProduct).where(DataProduct.slug == settings.product_slug))
    if product is None:
        product = DataProduct(
            slug=settings.product_slug,
            name="Ontario Electricity Demand",
            description=(
                "Governed hourly Ontario electricity demand and market demand, sourced from the "
                "IESO Hourly Ontario and Market Demand report. Provides a stable canonical schema, "
                "lineage, quality status, and derived daily/monthly/annual views."
            ),
            domain="energy",
            jurisdiction="ontario",
            owner="Ask Bhalo Data Products",
            product_status="beta",
            version=settings.data_product_version,
            update_frequency="daily",
            freshness_target="36 hours",
            freshness_target_hours=settings.freshness_target_hours,
            access_tier="public",
            documentation_path="docs/data-products/ontario-electricity-demand/README.md",
            grain="one row per Ontario market date and hour-ending",
            contract_path="docs/data-products/ontario-electricity-demand/data-contract.yaml",
            product_maturity="BETA",
            product_coverage="BASELINE",
            current_release_scope=(
                "Ontario hourly actual demand; Market demand; daily, monthly, and annual derived actual-demand metrics."
            ),
            reporting_frequency="hourly",
            expected_publication_delay_hours=24.0,
            expected_complete_after_hours=36.0,
            market_timezone="EST",
            reporting_calendar="ieso_hour_ending_1_24",
            partial_period_policy="expected_partial_after_source_frontier",
            historical_completeness_policy="flag_missing_closed_hours",
            lifecycle="BETA",
            delivery_status="READY",
            commercial_visible=True,
            data_available=True,
            api_available=True,
            download_available=True,
            catalogue_family="Ontario Demand & Adequacy",
            customer_problem=(
                "Need a governed hourly series of Ontario and market electricity demand that analysts "
                "and applications can reuse without reconstructing IESO reports."
            ),
            intended_users=(
                "Analysts, data scientists, and applications that need governed hourly Ontario and market demand."
            ),
        )
        session.add(product)
        session.flush()
    else:
        product.product_maturity = "BETA"
        product.product_coverage = product.product_coverage or "BASELINE"
        product.product_status = "beta"
        product.current_release_scope = (
            product.current_release_scope
            or "Ontario hourly actual demand; Market demand; daily, monthly, and annual derived actual-demand metrics."
        )
        product.freshness_target_hours = settings.freshness_target_hours
        product.reporting_frequency = product.reporting_frequency or "hourly"
        product.market_timezone = product.market_timezone or "EST"
        product.reporting_calendar = product.reporting_calendar or "ieso_hour_ending_1_24"
        product.partial_period_policy = product.partial_period_policy or "expected_partial_after_source_frontier"
        product.historical_completeness_policy = (
            product.historical_completeness_policy or "flag_missing_closed_hours"
        )
        product.expected_publication_delay_hours = product.expected_publication_delay_hours or 24.0
        product.expected_complete_after_hours = product.expected_complete_after_hours or 36.0
        product.lifecycle = "BETA"
        product.delivery_status = "READY"
        product.commercial_visible = True
        product.data_available = True
        product.api_available = True
        product.download_available = True
        product.catalogue_family = "Ontario Demand & Adequacy"
        product.customer_problem = (
            "Need a governed hourly series of Ontario and market electricity demand that analysts "
            "and applications can reuse without reconstructing IESO reports."
        )
        product.intended_users = (
            "Analysts, data scientists, and applications that need governed hourly Ontario and market demand."
        )

    if session.scalar(
        select(DataProductSource).where(
            DataProductSource.data_product_id == product.id,
            DataProductSource.source_dataset_id == dataset.id,
        )
    ) is None:
        session.add(
            DataProductSource(
                data_product_id=product.id,
                source_dataset_id=dataset.id,
                role="HISTORICAL",
                dependency_lifecycle="ACTIVE",
                required_for_current_release=True,
                relationship_kind="DEPENDENCY",
                notes="Active source for the published BETA actual-demand contract.",
            )
        )

    for metric_id in metric_ids:
        if session.scalar(
            select(DataProductMetric).where(
                DataProductMetric.data_product_id == product.id,
                DataProductMetric.metric_id == metric_id,
            )
        ) is None:
            session.add(DataProductMetric(data_product_id=product.id, metric_id=metric_id))

    if session.scalar(
        select(DataProductGeography).where(
            DataProductGeography.data_product_id == product.id,
            DataProductGeography.geography_id == ontario.id,
        )
    ) is None:
        session.add(DataProductGeography(data_product_id=product.id, geography_id=ontario.id))

    seed_transformations(session)
    _ = now
