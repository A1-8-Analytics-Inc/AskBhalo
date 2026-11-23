"""Increment 03 semantic overlay: forecasts, comparability, retention, entitlements."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.metadata.dictionary import register_source_field
from data_platform.models.catalog import DataProduct, DataProductMetric, DataProductSource, Metric
from data_platform.models.forecast import MetricComparability, ProductEntitlement
from data_platform.models.lineage import Transformation
from data_platform.models.semantic import CanonicalDataElement, CoverageMatrixRow, CuratedAsset, GlossaryTerm
from data_platform.models.source import SourceDataset
from data_platform.quality.product_semantics import coverage_from_assets

OWNER = "Ask Bhalo Data Products"
STEWARD = "Ask Bhalo Data Governance"

CURRENT_RELEASE_SCOPE_V13 = (
    "Ontario hourly actual demand; Market demand; derived actual-demand metrics; "
    "Day-Ahead and Pre-dispatch Total Load forecasts (issue × target hour); "
    "Real-time Totals 5-minute system measures. Forecast error versus Ontario Demand is not certified."
)


def seed_increment_03(session: Session) -> None:
    _seed_total_load_term(session)
    _seed_forecast_metrics(session)
    _seed_transformations(session)
    _activate_forecast_assets(session)
    _apply_source_activation(session)
    _seed_totals_dictionary(session)
    _seed_retention_and_publication(session)
    _seed_comparability(session)
    _seed_entitlements(session)
    _seed_forecast_graph(session)
    _refresh_product_copy(session)


def _find_ds(session: Session, *needles: str) -> SourceDataset | None:
    for row in session.scalars(select(SourceDataset)).all():
        blob = f"{row.slug} {row.name}".lower()
        if all(n in blob for n in needles):
            return row
    return None


def _upsert_metric(session: Session, spec: dict) -> Metric:
    row = session.scalar(select(Metric).where(Metric.slug == spec["slug"]))
    payload = {
        "display_name": spec["display_name"],
        "description": spec.get("business_definition") or spec["display_name"],
        "unit": spec.get("unit") or "megawatt",
        "unit_symbol": spec.get("unit_symbol") or "MW",
        "measure_type": spec.get("measure_type") or "power",
        "aggregation_behavior": spec.get("aggregation_type") or "as_published",
        "frequency": spec.get("time_grain") or "hourly",
        "domain": "energy",
        "methodology": spec.get("formula") or spec.get("technical_definition") or "",
        "source_definition": spec.get("technical_definition") or "",
        "owner": OWNER,
        "steward": STEWARD,
        "active": True,
    }
    payload.update({k: spec[k] for k in spec if k not in {"slug"} and hasattr(Metric, k)})
    if row is None:
        row = Metric(slug=spec["slug"], **payload)
        session.add(row)
        session.flush()
    else:
        for key, value in payload.items():
            if hasattr(row, key) and value is not None:
                setattr(row, key, value)
    return row


def _seed_total_load_term(session: Session) -> None:
    existing = session.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == "total_load"))
    spec = dict(
        slug="total_load",
        term="Total Load",
        preferred_term="Total Load",
        definition="IESO Totals-report measure of system load for a market hour, distinct from Ontario Demand.",
        business_definition=(
            "Total Load as published in Day-Ahead, Pre-dispatch, and Real-time Totals. "
            "It is not certified as identical to Ontario Demand."
        ),
        technical_definition="XML MarketQuantity 'Total Load', EnergyMW, hourly (DA/PD) or 5-minute (RT).",
        source_definition="IESO Totals reports MarketQuantity Total Load.",
        canonical_definition="Ask Bhalo stores Total Load as a forecast/system measure, not as Ontario Demand.",
        domain="energy",
        subdomain="forecast",
        jurisdiction="ontario",
        source_authority="IESO",
        status="active",
        owner=OWNER,
        steward=STEWARD,
    )
    if existing is None:
        session.add(GlossaryTerm(**spec))
    else:
        for key, value in spec.items():
            setattr(existing, key, value)
    element = session.scalar(select(CanonicalDataElement).where(CanonicalDataElement.slug == "total_load"))
    if element is None:
        session.add(
            CanonicalDataElement(
                slug="total_load",
                display_name="Total Load",
                description="IESO Totals Total Load (MW). Related to, not identical with, Ontario Demand.",
                canonical_data_type="number",
                unit="MW",
                domain="energy",
                status="active",
            )
        )


def _seed_forecast_metrics(session: Session) -> None:
    specs = [
        {
            "slug": "ieso_day_ahead_total_load",
            "display_name": "Day-Ahead Total Load MW",
            "metric_name": "Day-Ahead Total Load MW",
            "certification_status": "validated",
            "source_metric": True,
            "derived_metric": False,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "source",
            "formula": "Day-Ahead Totals MarketQuantity Total Load (EnergyMW)",
            "api_endpoint": "/api/v1/data-products/energy.ontario.electricity_demand/data?view=forecast",
            "business_definition": "IESO Day-Ahead Totals Total Load for a target market hour.",
            "technical_definition": (
                "One value per report version × target hour. Issue timestamp is DocHeader/CreatedAt (EST). "
                "Not Ontario Demand."
            ),
            "subdomain": "forecast",
            "known_limitations": "Approximately comparable to Ontario Demand only. Forecast error is not certified.",
        },
        {
            "slug": "ieso_predispatch_total_load",
            "display_name": "Pre-Dispatch Total Load MW",
            "metric_name": "Pre-Dispatch Total Load MW",
            "certification_status": "validated",
            "source_metric": True,
            "derived_metric": False,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "source",
            "formula": "Pre-dispatch Totals MarketQuantity Total Load (EnergyMW)",
            "api_endpoint": "/api/v1/data-products/energy.ontario.electricity_demand/data?view=forecast",
            "business_definition": "IESO Pre-dispatch Totals Total Load for a target market hour at a given issue time.",
            "technical_definition": "Multiple runs per target hour are preserved. Distinct from publisher file revisions.",
            "subdomain": "forecast",
            "known_limitations": "Approximately comparable to Ontario Demand only. Forecast error is not certified.",
        },
        {
            "slug": "ieso_realtime_ontario_demand",
            "display_name": "Real-Time Ontario Demand MW",
            "metric_name": "Real-Time Ontario Demand MW",
            "certification_status": "validated",
            "source_metric": True,
            "derived_metric": False,
            "time_grain": "5_minute",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "source",
            "formula": "Real-time Totals MarketQuantity ONTARIO DEMAND (EnergyMW)",
            "api_endpoint": "/api/v1/data-products/energy.ontario.electricity_demand/data",
            "business_definition": "Ontario Demand as published in Real-time Totals at five-minute intervals.",
            "technical_definition": "Different grain from the historical hourly Demand CSV. Not a replacement for that series.",
            "subdomain": "demand",
            "known_limitations": "5-minute grain. Hourly comparability requires an approved transformation.",
        },
        {
            "slug": "ieso_realtime_total_load",
            "display_name": "Real-Time Total Load MW",
            "metric_name": "Real-Time Total Load MW",
            "certification_status": "validated",
            "source_metric": True,
            "derived_metric": False,
            "time_grain": "5_minute",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "source",
            "formula": "Real-time Totals MarketQuantity Total Load (EnergyMW)",
            "business_definition": "Total Load in Real-time Totals. Empirically distinct from ONTARIO DEMAND in the same interval.",
            "technical_definition": "Retained as a system measure. Do not substitute for Ontario Demand.",
            "subdomain": "demand",
            "known_limitations": "Not Ontario Demand. Observed material difference versus ONTARIO DEMAND in the same report.",
        },
        {
            "slug": "forecast_error_mw",
            "display_name": "Forecast Error MW",
            "metric_name": "Forecast Error MW",
            "certification_status": "draft",
            "source_metric": False,
            "derived_metric": True,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "derived",
            "formula": "forecast_mw - actual_mw (positive = over-forecast)",
            "business_definition": "Signed forecast error. Not published until comparability is EXACTLY_COMPARABLE or an approved transformation exists.",
            "technical_definition": "Blocked for Total Load versus Ontario Demand (APPROXIMATELY_COMPARABLE).",
            "subdomain": "forecast",
            "known_limitations": "DRAFT. Not calculated for incomparable forecast/actual pairs.",
        },
        {
            "slug": "forecast_mae_mw",
            "display_name": "Mean Absolute Error MW",
            "metric_name": "Mean Absolute Error MW",
            "certification_status": "draft",
            "derived_metric": True,
            "source_metric": False,
            "time_grain": "analytical",
            "formula": "mean(|forecast - actual|)",
            "business_definition": "Governed MAE over comparable forecast-actual pairs. DRAFT until comparability is certified.",
            "technical_definition": "Requires error_publishable alignments.",
            "subdomain": "forecast",
        },
        {
            "slug": "forecast_rmse_mw",
            "display_name": "RMSE MW",
            "metric_name": "RMSE MW",
            "certification_status": "draft",
            "derived_metric": True,
            "source_metric": False,
            "time_grain": "analytical",
            "formula": "sqrt(mean((forecast - actual)^2))",
            "business_definition": "Root mean square error. DRAFT until comparability is certified.",
            "technical_definition": "Requires error_publishable alignments.",
            "subdomain": "forecast",
        },
        {
            "slug": "forecast_bias_mw",
            "display_name": "Forecast Bias MW",
            "metric_name": "Forecast Bias MW",
            "certification_status": "draft",
            "derived_metric": True,
            "source_metric": False,
            "time_grain": "analytical",
            "formula": "mean(forecast - actual)",
            "business_definition": "Mean signed error. Positive = systematic over-forecast. DRAFT.",
            "technical_definition": "Requires error_publishable alignments.",
            "subdomain": "forecast",
        },
    ]
    for spec in specs:
        _upsert_metric(session, spec)

    for slug, limitation in {
        "day_ahead_forecast_demand": (
            "DRAFT alias. The ingested series is IESO Total Load, not Ontario Demand. "
            "Use ieso_day_ahead_total_load. Forecast error is not certified."
        ),
        "predispatch_forecast_demand": (
            "DRAFT alias. The ingested series is IESO Total Load, not Ontario Demand. "
            "Use ieso_predispatch_total_load. Forecast error is not certified."
        ),
        "day_ahead_forecast_error_mw": "DRAFT. Blocked: Total Load is only APPROXIMATELY_COMPARABLE to Ontario Demand.",
        "day_ahead_forecast_error_pct": "DRAFT. Percentage error is not published; denominator near zero is unsafe.",
        "predispatch_forecast_error_mw": "DRAFT. Blocked: Total Load is only APPROXIMATELY_COMPARABLE to Ontario Demand.",
        "predispatch_forecast_error_pct": "DRAFT. Percentage error is not published.",
    }.items():
        metric = session.scalar(select(Metric).where(Metric.slug == slug))
        if metric:
            metric.certification_status = "draft"
            metric.known_limitations = limitation


def _seed_transformations(session: Session) -> None:
    specs = [
        {
            "id": "rt_interval_mean_to_hourly",
            "name": "Real-time interval mean to hourly",
            "description": "Mean of 5-minute Real-time Totals intervals within an hour-ending. Not approved for certified error.",
            "version": "0.1.0",
            "code_reference": "data_platform/forecast",
            "active": False,
        },
    ]
    for spec in specs:
        row = session.get(Transformation, spec["id"])
        if row is None:
            session.add(Transformation(**spec))
        else:
            for key, value in spec.items():
                if key != "id":
                    setattr(row, key, value)
    session.flush()


def _activate_forecast_assets(session: Session) -> None:
    product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    if product is None:
        return
    assets = [
        {
            "slug": "energy_ontario_demand_forecast_dayahead_hourly",
            "name": "Demand Forecasts — Day-Ahead",
            "description": (
                "Day-Ahead Totals Total Load by forecast report version and target market hour. "
                "This is Total Load, not Ontario Demand."
            ),
            "grain": "forecast report/version × target market hour",
            "measurement_type": "FORECAST",
            "physical_table": "cur_forecast_observations",
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/dayahead-demand-forecast.yaml",
            "status": "published",
            "lifecycle": "ACTIVE",
            "in_current_contract": True,
            "health_status": "unknown",
            "reporting_frequency": "daily",
            "expected_publication_delay_hours": 6.0,
            "expected_complete_after_hours": 12.0,
            "market_timezone": "EST",
            "reporting_calendar": "ieso_hour_ending_1_24",
        },
        {
            "slug": "energy_ontario_demand_forecast_predispatch_hourly",
            "name": "Demand Forecasts — Pre-Dispatch",
            "description": (
                "Pre-dispatch Totals Total Load by forecast issue/run and target market hour. "
                "Successive runs for the same target hour are preserved."
            ),
            "grain": "forecast issue/run × target market hour",
            "measurement_type": "FORECAST",
            "physical_table": "cur_forecast_observations",
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/predispatch-demand-forecast.yaml",
            "status": "published",
            "lifecycle": "ACTIVE",
            "in_current_contract": True,
            "health_status": "unknown",
            "reporting_frequency": "hourly",
            "expected_publication_delay_hours": 1.0,
            "expected_complete_after_hours": 2.0,
            "market_timezone": "EST",
            "reporting_calendar": "ieso_hour_ending_1_24",
        },
        {
            "slug": "energy_ontario_system_demand_realtime",
            "name": "Real-Time System Demand",
            "description": (
                "Real-time Totals 5-minute intervals including ONTARIO DEMAND and Total Load. "
                "Coexists with historical hourly Ontario Demand; does not replace it."
            ),
            "grain": "report version × 5-minute interval",
            "measurement_type": "ACTUAL",
            "physical_table": "cur_energy_realtime_interval",
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/realtime-system-demand.yaml",
            "status": "published",
            "lifecycle": "ACTIVE",
            "in_current_contract": True,
            "health_status": "unknown",
            "reporting_frequency": "5_minute",
            "expected_publication_delay_hours": 0.25,
            "expected_complete_after_hours": 1.0,
            "market_timezone": "EST",
            "reporting_calendar": "ieso_hour_ending_1_24",
        },
    ]
    for spec in assets:
        row = session.scalar(
            select(CuratedAsset).where(CuratedAsset.data_product_id == product.id, CuratedAsset.slug == spec["slug"])
        )
        if row is None:
            session.add(CuratedAsset(data_product_id=product.id, **spec))
        else:
            for key, value in spec.items():
                setattr(row, key, value)

    metric_slugs = [
        "ieso_day_ahead_total_load",
        "ieso_predispatch_total_load",
        "ieso_realtime_ontario_demand",
        "ieso_realtime_total_load",
        "forecast_error_mw",
        "forecast_mae_mw",
        "forecast_rmse_mw",
        "forecast_bias_mw",
        "day_ahead_forecast_demand",
        "predispatch_forecast_demand",
    ]
    in_release = {
        "ieso_day_ahead_total_load",
        "ieso_predispatch_total_load",
        "ieso_realtime_ontario_demand",
        "ieso_realtime_total_load",
    }
    for slug in metric_slugs:
        metric = session.scalar(select(Metric).where(Metric.slug == slug))
        if metric is None:
            continue
        link = session.scalar(
            select(DataProductMetric).where(
                DataProductMetric.data_product_id == product.id,
                DataProductMetric.metric_id == metric.id,
            )
        )
        if link is None:
            session.add(
                DataProductMetric(
                    data_product_id=product.id,
                    metric_id=metric.id,
                    in_current_release=slug in in_release,
                )
            )
        else:
            if slug in in_release:
                link.in_current_release = True


def _apply_source_activation(session: Session) -> None:
    product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    if product is None:
        return
    specs = [
        (
            _find_ds(session, "day-ahead totals"),
            {
                "role": "SUPPORTING",
                "dependency_lifecycle": "ACTIVE",
                "required_for_current_release": True,
                "relationship_kind": "DEPENDENCY",
                "notes": "Active Day-Ahead Totals forecast source. Total Load is not Ontario Demand.",
            },
            "ieso_day_ahead_total_load",
        ),
        (
            _find_ds(session, "pre-dispatch totals"),
            {
                "role": "SUPPORTING",
                "dependency_lifecycle": "ACTIVE",
                "required_for_current_release": True,
                "relationship_kind": "DEPENDENCY",
                "notes": "Active Pre-dispatch Totals forecast source. Multiple runs per target hour are retained.",
            },
            "ieso_predispatch_total_load",
        ),
        (
            _find_ds(session, "real-time totals") or _find_ds(session, "realtime_totals"),
            {
                "role": "PRIMARY",
                "dependency_lifecycle": "ACTIVE",
                "required_for_current_release": False,
                "relationship_kind": "DEPENDENCY",
                "notes": (
                    "Live 5-minute actuals source. Not required for the hourly historical contract. "
                    "Does not replace Hourly Ontario and Market Demand."
                ),
            },
            "ieso_realtime_ontario_demand",
        ),
    ]
    metric_by_slug = {m.slug: m for m in session.scalars(select(Metric)).all()}
    for dataset, spec, metric_slug in specs:
        if dataset is None:
            continue
        dataset.productization_status = "productized"
        existing = session.scalar(
            select(DataProductSource).where(
                DataProductSource.data_product_id == product.id,
                DataProductSource.source_dataset_id == dataset.id,
            )
        )
        if existing is None:
            session.add(DataProductSource(data_product_id=product.id, source_dataset_id=dataset.id, **spec))
        else:
            for key, value in spec.items():
                setattr(existing, key, value)
        from data_platform.metadata.semantic_seed import _prio

        _prio(session, dataset.id, spec["role"])
        metric = metric_by_slug.get(metric_slug)
        if metric is None:
            continue
        coverage = session.scalar(
            select(CoverageMatrixRow).where(
                CoverageMatrixRow.data_product_id == product.id,
                CoverageMatrixRow.source_dataset_id == dataset.id,
                CoverageMatrixRow.metric_id == metric.id,
            )
        )
        body = {k: spec[k] for k in spec}
        if coverage is None:
            session.add(
                CoverageMatrixRow(
                    data_product_id=product.id,
                    source_dataset_id=dataset.id,
                    metric_id=metric.id,
                    **body,
                )
            )
        else:
            for key, value in body.items():
                setattr(coverage, key, value)


def _seed_totals_dictionary(session: Session) -> None:
    elements = {row.slug: row for row in session.scalars(select(CanonicalDataElement)).all()}
    mapping = [
        (
            _find_ds(session, "day-ahead totals"),
            "one forecast report version × target market hour",
            [
                ("CreatedAt", "forecast_issue_timestamp", "Report created at", True, False, "timestamp"),
                ("DeliveryDate", "target_market_date", "Valid trade date", True, False, "market_date"),
                ("DeliveryHour", "target_hour_ending", "Target hour ending", True, False, "hour_ending"),
                ("Total Load", "total_load_mw", "Total Load", False, True, "total_load"),
                ("Total Energy", "total_energy_mw", "Total Energy", False, True, "available_energy"),
                ("Total Loss", "total_loss_mw", "Total Loss", False, True, "system_losses"),
                ("Total Dispatch Load", "dispatchable_load_mw", "Total Dispatch Load", False, True, None),
                ("Total 10S", "total_10s_mw", "Total 10S", False, True, "operating_reserve"),
                ("Total 10N", "total_10n_mw", "Total 10N", False, True, "operating_reserve"),
                ("Total 30R", "total_30r_mw", "Total 30R", False, True, "operating_reserve"),
            ],
        ),
        (
            _find_ds(session, "pre-dispatch totals"),
            "one forecast issue/run × target market hour",
            [
                ("CreatedAt", "forecast_issue_timestamp", "Report created at", True, False, "timestamp"),
                ("DeliveryDate", "target_market_date", "Valid dispatch/trade date", True, False, "market_date"),
                ("DeliveryHour", "target_hour_ending", "Target hour ending", True, False, "hour_ending"),
                ("Total Load", "total_load_mw", "Total Load", False, True, "total_load"),
                ("Total Energy", "total_energy_mw", "Total Energy", False, True, "available_energy"),
                ("Total Loss", "total_loss_mw", "Total Loss", False, True, "system_losses"),
                (
                    "Total Dispatchable Load Scheduled OFF",
                    "dispatchable_load_mw",
                    "Dispatchable load scheduled off",
                    False,
                    True,
                    None,
                ),
                ("Total 10S", "total_10s_mw", "Total 10S", False, True, "operating_reserve"),
                ("Total 10N", "total_10n_mw", "Total 10N", False, True, "operating_reserve"),
                ("Total 30R", "total_30r_mw", "Total 30R", False, True, "operating_reserve"),
            ],
        ),
        (
            _find_ds(session, "real-time totals"),
            "one report version × 5-minute interval",
            [
                ("CreatedAt", "report_created_at", "Report created at", True, False, "timestamp"),
                ("DeliveryDate", "market_date", "Delivery date", True, False, "market_date"),
                ("DeliveryHour", "hour_ending", "Delivery hour ending", True, False, "hour_ending"),
                ("Interval", "interval_number", "Interval 1–12", True, False, None),
                ("ONTARIO DEMAND", "ontario_demand_mw", "Ontario Demand", False, True, "electricity_demand"),
                ("Total Load", "total_load_mw", "Total Load", False, True, "total_load"),
                ("Total Energy", "total_energy_mw", "Total Energy", False, True, "available_energy"),
                ("Total Loss", "total_loss_mw", "Total Loss", False, True, "system_losses"),
                ("Flag", "flag", "DSO flag", False, False, None),
            ],
        ),
    ]
    for dataset, grain, fields in mapping:
        if dataset is None:
            continue
        for source_name, canonical, display, is_key, is_measure, element_slug in fields:
            spec = {
                "source_field_name": source_name,
                "canonical_field_name": canonical,
                "display_name": display,
                "description": display,
                "physical_data_type": "number" if is_measure else "string",
                "canonical_data_type": "number" if is_measure else "string",
                "unit": "MW" if is_measure else None,
                "nullable": not is_key,
                "grain": grain,
                "source_definition": f"IESO Totals XML {source_name}.",
                "canonical_definition": display,
                "is_key": is_key,
                "is_measure": is_measure,
                "is_dimension": is_key,
                "quality_criticality": "critical" if is_key or source_name in {"Total Load", "ONTARIO DEMAND"} else "standard",
            }
            register_source_field(
                session,
                source_dataset_id=dataset.id,
                spec=spec,
                canonical_element=elements.get(element_slug) if element_slug else None,
                mapping_type="related" if element_slug in {"electricity_demand", "total_load"} and source_name == "Total Load" else "exact",
            )


def _seed_retention_and_publication(session: Session) -> None:
    configs = [
        (
            _find_ds(session, "day-ahead totals"),
            dict(
                source_retention_type="ROLLING_WINDOW",
                source_class="EPHEMERAL_PUBLIC_SOURCE",
                published_retention_days=30,
                archive_available=False,
                capture_priority=10,
                historical_loss_risk="HIGH",
                reporting_frequency="daily",
                report_frequency="daily",
                expected_frequency="daily",
                expected_publication_delay_hours=6.0,
                expected_complete_after_hours=12.0,
                market_timezone="EST",
                reporting_calendar="ieso_hour_ending_1_24",
                data_grain="hourly",
                ingestion_priority=10,
            ),
        ),
        (
            _find_ds(session, "pre-dispatch totals"),
            dict(
                source_retention_type="ROLLING_WINDOW",
                source_class="EPHEMERAL_PUBLIC_SOURCE",
                published_retention_days=30,
                archive_available=False,
                capture_priority=10,
                historical_loss_risk="HIGH",
                reporting_frequency="hourly",
                report_frequency="hourly",
                expected_frequency="hourly",
                expected_publication_delay_hours=1.0,
                expected_complete_after_hours=2.0,
                market_timezone="EST",
                reporting_calendar="ieso_hour_ending_1_24",
                data_grain="hourly",
                ingestion_priority=10,
            ),
        ),
        (
            _find_ds(session, "real-time totals"),
            dict(
                source_retention_type="ROLLING_WINDOW",
                source_class="EPHEMERAL_PUBLIC_SOURCE",
                published_retention_days=30,
                archive_available=False,
                capture_priority=5,
                historical_loss_risk="HIGH",
                reporting_frequency="5_minute",
                report_frequency="5_minute",
                expected_frequency="5_minute",
                expected_publication_delay_hours=0.25,
                expected_complete_after_hours=1.0,
                market_timezone="EST",
                reporting_calendar="ieso_hour_ending_1_24",
                data_grain="5-minute interval",
                ingestion_priority=5,
            ),
        ),
        (
            session.scalar(select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand")),
            dict(
                source_retention_type="PERMANENT",
                source_class="ARCHIVAL_PUBLIC_SOURCE",
                published_retention_days=None,
                archive_available=True,
                capture_priority=50,
                historical_loss_risk="LOW",
            ),
        ),
    ]
    for dataset, values in configs:
        if dataset is None:
            continue
        for key, value in values.items():
            setattr(dataset, key, value)


def _seed_comparability(session: Session) -> None:
    pairs = [
        (
            "ieso_day_ahead_total_load",
            "ontario_electricity_demand",
            "APPROXIMATELY_COMPARABLE",
            (
                "Day-Ahead Totals publish Total Load, not Ontario Demand. Live samples show Total Load "
                "materially different from ONTARIO DEMAND in Real-time Totals. Forecast error is not certified."
            ),
            None,
            False,
        ),
        (
            "ieso_predispatch_total_load",
            "ontario_electricity_demand",
            "APPROXIMATELY_COMPARABLE",
            "Pre-dispatch Totals publish Total Load. Not certified comparable to hourly Ontario Demand.",
            None,
            False,
        ),
        (
            "ieso_day_ahead_total_load",
            "ieso_realtime_total_load",
            "COMPARABLE_WITH_TRANSFORMATION",
            "Same MarketQuantity name (Total Load) at different grains (hourly vs 5-minute). Transformation not approved.",
            "rt_interval_mean_to_hourly",
            False,
        ),
        (
            "ieso_realtime_ontario_demand",
            "ontario_electricity_demand",
            "COMPARABLE_WITH_TRANSFORMATION",
            "Same publisher name and unit; grain is 5-minute vs hourly. Mean-of-intervals transformation is not approved.",
            "rt_interval_mean_to_hourly",
            False,
        ),
        (
            "day_ahead_forecast_demand",
            "ontario_electricity_demand",
            "APPROXIMATELY_COMPARABLE",
            "Legacy DRAFT alias of Day-Ahead Total Load. Not certified for forecast error.",
            None,
            False,
        ),
        (
            "predispatch_forecast_demand",
            "ontario_electricity_demand",
            "APPROXIMATELY_COMPARABLE",
            "Legacy DRAFT alias of Pre-dispatch Total Load. Not certified for forecast error.",
            None,
            False,
        ),
    ]
    now = datetime.now(timezone.utc)
    for forecast_slug, actual_slug, status, rationale, transform, approved in pairs:
        forecast = session.scalar(select(Metric).where(Metric.slug == forecast_slug))
        actual = session.scalar(select(Metric).where(Metric.slug == actual_slug))
        if forecast is None or actual is None:
            continue
        row = session.scalar(
            select(MetricComparability).where(
                MetricComparability.forecast_metric_id == forecast.id,
                MetricComparability.actual_metric_id == actual.id,
            )
        )
        payload = dict(
            comparability_status=status,
            rationale=rationale,
            transformation_id=transform,
            transformation_approved=approved,
            source_authority="IESO Totals report schema + Ask Bhalo Increment 03 review",
            validated_by="Ask Bhalo Data Governance",
            validated_at=now,
        )
        if row is None:
            session.add(
                MetricComparability(
                    forecast_metric_id=forecast.id,
                    actual_metric_id=actual.id,
                    **payload,
                )
            )
        else:
            for key, value in payload.items():
                setattr(row, key, value)


def _seed_entitlements(session: Session) -> None:
    slug = "energy.ontario.electricity_demand"
    for tier, years in (("FREE", 1), ("PAID", 5)):
        row = session.scalar(
            select(ProductEntitlement).where(
                ProductEntitlement.product_slug == slug,
                ProductEntitlement.tier == tier,
            )
        )
        if row is None:
            session.add(
                ProductEntitlement(
                    tier=tier,
                    product_slug=slug,
                    history_years=years,
                    api_access=True,
                    download_access=True,
                    analytics_access=True,
                )
            )
        else:
            row.history_years = years


def _seed_forecast_graph(session: Session) -> None:
    from data_platform.metadata.semantic_seed import _edge

    da = _find_ds(session, "day-ahead totals")
    pd = _find_ds(session, "pre-dispatch totals")
    rt = _find_ds(session, "real-time totals")
    hist = session.scalar(select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand"))
    product = "energy.ontario.electricity_demand"
    if da:
        _edge(session, "CuratedAsset", "energy_ontario_demand_forecast_dayahead_hourly", "FORECASTS", "Metric", "ontario_electricity_demand", "increment_03")
        _edge(session, "Metric", "ieso_day_ahead_total_load", "FORECASTS", "Metric", "ontario_electricity_demand", "increment_03")
        _edge(session, "Metric", "ieso_day_ahead_total_load", "COMPARED_WITH", "Metric", "ontario_electricity_demand", "increment_03")
        _edge(session, "SourceDataset", da.slug, "DATASET_SUPPORTS_METRIC", "Metric", "ieso_day_ahead_total_load", "increment_03")
        _edge(session, "QualityRule", "DQ-FCST-001", "QUALITY_RULE_VALIDATES_DATASET", "SourceDataset", da.slug, "increment_03")
    if pd:
        _edge(session, "CuratedAsset", "energy_ontario_demand_forecast_predispatch_hourly", "FORECASTS", "Metric", "ontario_electricity_demand", "increment_03")
        _edge(session, "Metric", "ieso_predispatch_total_load", "FORECASTS", "Metric", "ontario_electricity_demand", "increment_03")
        _edge(session, "Metric", "ieso_predispatch_total_load", "COMPARED_WITH", "Metric", "ontario_electricity_demand", "increment_03")
        _edge(session, "SourceDataset", pd.slug, "DATASET_SUPPORTS_METRIC", "Metric", "ieso_predispatch_total_load", "increment_03")
        if da:
            _edge(session, "Metric", "ieso_predispatch_total_load", "REFINES", "Metric", "ieso_day_ahead_total_load", "increment_03")
            _edge(session, "CuratedAsset", "energy_ontario_demand_forecast_predispatch_hourly", "REFINES", "CuratedAsset", "energy_ontario_demand_forecast_dayahead_hourly", "increment_03")
    if rt:
        _edge(session, "SourceDataset", rt.slug, "DATASET_SUPPORTS_METRIC", "Metric", "ieso_realtime_ontario_demand", "increment_03")
        _edge(session, "Metric", "ieso_realtime_ontario_demand", "COMPARED_WITH", "Metric", "ontario_electricity_demand", "increment_03")
        if hist:
            _edge(session, "SourceDataset", hist.slug, "HISTORICAL_CONTINUATION_OF", "SourceDataset", rt.slug, "increment_03")
    _edge(session, "Metric", "forecast_error_mw", "DERIVED_FROM", "Metric", "ieso_day_ahead_total_load", "increment_03")
    _edge(session, "Metric", "forecast_error_mw", "DERIVED_FROM", "Metric", "ontario_electricity_demand", "increment_03")
    _edge(session, "CuratedAsset", "energy_ontario_demand_forecast_dayahead_hourly", "FORECAST_FOR", "CuratedAsset", "energy_ontario_system_demand_hourly", "increment_03")
    _edge(session, "CuratedAsset", "energy_ontario_demand_forecast_predispatch_hourly", "FORECAST_FOR", "CuratedAsset", "energy_ontario_system_demand_hourly", "increment_03")
    _edge(session, "DataProduct", product, "PRODUCT_CONTAINS_ASSET", "CuratedAsset", "energy_ontario_demand_forecast_dayahead_hourly", "increment_03")
    _edge(session, "DataProduct", product, "PRODUCT_CONTAINS_ASSET", "CuratedAsset", "energy_ontario_demand_forecast_predispatch_hourly", "increment_03")
    _edge(session, "DataProduct", product, "PRODUCT_CONTAINS_ASSET", "CuratedAsset", "energy_ontario_system_demand_realtime", "increment_03")
    _edge(session, "ReportVersion", "publisher_file_version", "SUPERSEDES", "ReportVersion", "prior_publisher_file_version", "increment_03")


def _refresh_product_copy(session: Session) -> None:
    product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    if product is None:
        return
    product.current_release_scope = CURRENT_RELEASE_SCOPE_V13
    product.description = (
        "BETA Ontario electricity demand product with forecast-versus-actual intelligence. "
        "Published actuals remain hourly Ontario and Market Demand. Day-Ahead and Pre-dispatch "
        "Total Load forecasts are captured with issue time, target hour, and horizon. "
        "Real-time Totals provide 5-minute system measures and coexist with the historical CSV. "
        "Forecast error versus Ontario Demand is not certified because Total Load is only "
        "approximately comparable."
    )
    assets = session.scalars(select(CuratedAsset).where(CuratedAsset.data_product_id == product.id)).all()
    product.product_coverage = coverage_from_assets(assets)
    product.product_maturity = "BETA"
