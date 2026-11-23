from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.models.catalog import (
    DataProduct,
    DataProductMetric,
    DataProductSource,
    Metric,
    ProductDomain,
    ProductFamily,
    ProductFamilyMember,
)
from data_platform.models.semantic import (
    CanonicalDataElement,
    CoverageMatrixRow,
    CuratedAsset,
    DataElement,
    FieldElementMap,
    GlossaryTerm,
    SemanticEdge,
    SourcePrioritization,
    TermRelation,
)
from data_platform.models.source import SourceDataset
from data_platform.metadata.dictionary import register_source_field
from data_platform.quality.product_semantics import CURRENT_RELEASE_METRICS, CURRENT_RELEASE_SCOPE

OWNER = "Ask Bhalo Data Products"
STEWARD = "Ask Bhalo Data Governance"


def seed_semantic_layer(session: Session) -> None:
    terms = _seed_glossary(session)
    elements = _seed_canonical_elements(session)
    _seed_term_relations(session, terms)
    _seed_metrics(session, terms)
    _seed_demand_dictionary(session, elements)
    _seed_product_family(session)
    _compose_demand_product(session, terms, elements)
    _seed_graph(session)
    _seed_quality_graph(session)
    _seed_known_source_gaps(session)
    from data_platform.metadata.increment03_seed import seed_increment_03
    from data_platform.metadata.increment04_seed import seed_increment_04

    seed_increment_03(session)
    seed_increment_04(session)
    from data_platform.metadata.increment032_seed import seed_increment_032

    seed_increment_032(session)
    from data_platform.metadata.increment033_seed import seed_increment_033

    seed_increment_033(session)
    from data_platform.metadata.increment034_seed import seed_increment_034
    from data_platform.metadata.increment05_seed import seed_increment_05

    seed_increment_034(session)
    seed_increment_05(session)


def _upsert_term(session: Session, spec: dict) -> GlossaryTerm:
    row = session.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == spec["slug"]))
    if row is None:
        row = GlossaryTerm(**spec)
        session.add(row)
        session.flush()
    else:
        for key, value in spec.items():
            setattr(row, key, value)
    return row


def _seed_glossary(session: Session) -> dict[str, GlossaryTerm]:
    specs = [
        _term("ontario_demand", "Ontario Demand", "Ontario Demand",
              "Energy withdrawn from the IESO-controlled grid to serve Ontario load, including transmission losses, excluding exports.",
              "IESO publishes this as the Ontario Demand column / DSO constrained Ontario demand.",
              "Ask Bhalo canonical: Ontario system demand in MW at hour-ending grain.",
              "demand", "IESO"),
        _term("market_demand", "Market Demand", "Market Demand",
              "Ontario Demand plus export schedules — energy scheduled in the IESO-administered market.",
              "IESO Market Demand column.",
              "Ask Bhalo canonical: market-wide demand MW; not equivalent to Ontario Demand.",
              "demand", "IESO"),
        _term("electricity_demand", "Electricity Demand", "Electricity Demand",
              "Power required to serve electrical load over a defined interval, expressed in MW.",
              "Generic engineering term; IESO does not publish a field with this exact name.",
              "Ask Bhalo umbrella term covering Ontario Demand, Market Demand, and related demand measures.",
              "demand", "Ask Bhalo"),
        _term("electricity_consumption", "Electricity Consumption", "Electricity Consumption",
              "Energy used by end customers over an interval, typically kWh or MWh — not the same as system demand MW.",
              "IESO Hourly Electricity Consumption Data is kWh by FSA for residential and small GS <50 kW.",
              "Ask Bhalo keeps consumption distinct from Ontario Demand. Do not treat FSA kWh as system MW.",
              "consumption", "IESO"),
        _term("load", "Load", "Load",
              "Electrical power drawn by connected devices. In IESO prose, 'expected load' in forecast totals is a demand forecast, not metered consumption.",
              "Appears in Day-ahead and Pre-dispatch Totals descriptions as expected load.",
              "Ask Bhalo: do not synonymize Load with Ontario Demand without stating forecast vs actual.",
              "demand", "IESO"),
        _term("hourly_demand", "Hourly Demand", "Hourly Demand",
              "Demand observed or forecast for a one-hour market interval.",
              "IESO hour-ending 1–24 convention.",
              "Ask Bhalo hourly grain uses EST year-round hour-ending.",
              "demand", "Ask Bhalo"),
        _term("peak_demand", "Peak Demand", "Peak Demand",
              "Maximum demand observed over a defined period.",
              "IESO transmission tariff peak reports identify peak trading hour in a month.",
              "Ask Bhalo daily/monthly/annual peak is max of hourly Ontario Demand MW in that period.",
              "demand", "IESO"),
        _term("system_demand", "System Demand", "System Demand",
              "Demand as seen by the IESO-controlled grid, used for operations and transmission tariff peaks.",
              "Transmission Tariff Peak System Demand reports.",
              "Related to Ontario Demand but tariff peak series is a distinct product asset.",
              "demand", "IESO"),
        _term("forecast_demand", "Forecast Demand", "Forecast Demand",
              "A projected demand value issued before the target interval.",
              "Day-ahead and Pre-dispatch Totals describe expected load.",
              "Must carry issue time, target time, and horizon. Never stored as an actual.",
              "forecast", "IESO"),
        _term("day_ahead_demand", "Day-Ahead Demand", "Day-Ahead Demand",
              "Demand forecast established by the Day-Ahead Calculation Engine.",
              "Day-ahead Totals Report.",
              "Forecast measurement_type, not actual Ontario Demand.",
              "forecast", "IESO"),
        _term("pre_dispatch_demand", "Pre-Dispatch Demand", "Pre-Dispatch Demand",
              "Updated demand forecast from the pre-dispatch algorithm run.",
              "Pre-dispatch Totals Report.",
              "Closer-to-real-time forecast than day-ahead; still not an actual.",
              "forecast", "IESO"),
        _term("real_time_demand", "Real-Time Demand", "Real-Time Demand",
              "Demand established in real time by the constrained DSO run.",
              "Real-time Totals Report (Ontario and Market Demand).",
              "Ask Bhalo actuals for the demand product; historical continuation is the hourly Demand CSV.",
              "demand", "IESO"),
        _term("available_energy", "Available Energy", "Available Energy",
              "Energy available to the market in a forecast horizon, as published in totals reports.",
              "Day-ahead and Pre-dispatch Totals.",
              "Not a demand metric. Separate canonical element.",
              "supply", "IESO"),
        _term("operating_reserve", "Operating Reserve", "Operating Reserve",
              "Capacity scheduled to respond to contingencies. IESO publishes requirements, schedules, shortfalls, and OR LMPs.",
              "Operating Reserve category reports.",
              "OR is not demand. Abbreviation OR maps here, not to 'Ontario'.",
              "operating_reserve", "IESO"),
        _term("system_losses", "System Losses", "System Losses",
              "Energy lost on the IESO-controlled grid in a totals/forecast horizon.",
              "Totals reports include losses.",
              "Distinct from demand; may be a supporting measure later.",
              "transmission", "IESO"),
        _term("forward_sortation_area", "Forward Sortation Area", "Forward Sortation Area",
              "First three characters of a Canadian postal code, used to aggregate smart-meter consumption.",
              "IESO Hourly Electricity Consumption Data.",
              "FSA is geography, not a demand MW series.",
              "geography", "Canada Post / IESO"),
        _term("industrial_load", "Industrial Load", "Industrial Load",
              "Load consumption attributed to industrial NAICS sectors in the IESO-administered markets.",
              "Industrial Load by Sector Report. Assignments are approximate.",
              "Component context for Ontario demand, not a substitute for system demand.",
              "demand", "IESO"),
        _term("customer_class", "Customer Class", "Customer Class",
              "Settlement grouping such as Class A / Class B, residential, or small general service.",
              "Appears in Global Adjustment and consumption reports.",
              "Not equivalent to industrial NAICS sector.",
              "market", "IESO"),
        _term("generator_output", "Generator Output", "Generator Output",
              "Energy produced by generating facilities over an interval.",
              "Generator Output and Capability reports.",
              "Supply concept, not demand.",
              "supply", "IESO"),
        _term("generator_capability", "Generator Capability", "Generator Capability",
              "Maximum output a facility could be expected to produce; variable generation may show forecast instead.",
              "Generator Output and Capability Report.",
              "Distinct from output.",
              "supply", "IESO"),
        _term("fuel_type", "Fuel Type", "Fuel Type",
              "Generation grouping such as nuclear, hydro, gas, wind, solar.",
              "Generator Output by Fuel Type reports.",
              "Dimension, not a measure.",
              "supply", "IESO"),
        _term("locational_marginal_price", "Locational Marginal Price", "Locational Marginal Price",
              "Nodal energy or operating-reserve price and its components from IESO calculation engines.",
              "Day-ahead, pre-dispatch, and real-time LMP reports.",
              "LMP is a price, not a demand metric.",
              "price", "IESO"),
        _term("ontario_zonal_price", "Ontario Zonal Price", "Ontario Zonal Price",
              "Ontario-wide zonal energy price (OZP) published for day-ahead, pre-dispatch, and real-time.",
              "Ontario Zonal Energy Price reports.",
              "OZP is not HOEP and not LMP at a node.",
              "price", "IESO"),
        _term("intertie", "Intertie", "Intertie",
              "Interconnection between Ontario and a neighbouring jurisdiction.",
              "Intertie schedule, flow, limits, and price reports.",
              "Geography/market interface, not a demand series.",
              "transmission", "IESO"),
        _term("imports", "Imports", "Imports",
              "Energy scheduled or flowing into Ontario over interties.",
              "Intertie Schedule and Flow.",
              "Related to Market Demand via exports/imports but not Ontario Demand.",
              "transmission", "IESO"),
        _term("exports", "Exports", "Exports",
              "Energy scheduled or flowing out of Ontario. Market Demand includes export schedules.",
              "Intertie Schedule and Flow; Market Demand definition.",
              "The increment that typically explains Market Demand minus Ontario Demand.",
              "transmission", "IESO"),
        _term("transmission_constraint", "Transmission Constraint", "Transmission Constraint",
              "A security or facility limit that binds dispatch or prices.",
              "Security constraint and facility limits reports.",
              "Not a demand metric.",
              "transmission", "IESO"),
        _term("system_adequacy", "System Adequacy", "System Adequacy",
              "Assessment of whether available resources can meet Ontario's electricity requirements over a horizon.",
              "Adequacy Report — today plus next 34 days.",
              "Adequacy is a planning/operations view, not historical actual demand.",
              "adequacy", "IESO"),
        _term("data_freshness", "Data Freshness", "Data Freshness",
              "How recently an observation or dataset was published relative to its reporting interval and expected cadence.",
              "Ask Bhalo operational trust concept.",
              "Freshness is evaluated against expected_complete_after, not against unpublished hours of an open day.",
              "quality", "Ask Bhalo"),
        _term("data_completeness", "Data Completeness", "Data Completeness",
              "Whether all observations expected for a closed reporting period are present at the declared grain.",
              "Ask Bhalo operational trust concept.",
              "Completeness states: COMPLETE, EXPECTED_PARTIAL, SOURCE_LAG, PROCESSING_LAG, MISSING, UNKNOWN.",
              "quality", "Ask Bhalo"),
        _term("source_lag", "Source Lag", "Source Lag",
              "The authoritative publisher is behind its normal publishing behaviour for a closed period.",
              "Ask Bhalo operational trust concept.",
              "SOURCE_LAG is an inherited publisher issue, not an Ask Bhalo processing failure.",
              "quality", "Ask Bhalo"),
        _term("processing_lag", "Processing Lag", "Processing Lag",
              "Ask Bhalo has not ingested or published an available source update within its configured freshness window.",
              "Ask Bhalo operational trust concept.",
              "Canonical name PROCESSING_LAG (legacy alias LATE). Distinct from Source Lag.",
              "quality", "Ask Bhalo"),
        _term("expected_partial_period", "Expected Partial Period", "Expected Partial Period",
              "A reporting interval that is still open or that the publisher has not yet reasonably completed.",
              "Ask Bhalo operational trust concept.",
              "EXPECTED_PARTIAL must not automatically degrade product health.",
              "quality", "Ask Bhalo"),
        _term("closed_reporting_period", "Closed Reporting Period", "Closed Reporting Period",
              "A market interval whose end timestamp has passed and for which a complete set of observations is expected.",
              "Ask Bhalo operational trust concept.",
              "Missing hours in a closed period are MISSING, not EXPECTED_PARTIAL.",
              "quality", "Ask Bhalo"),
        _term("missing_observation", "Missing Observation", "Missing Observation",
              "An observation expected under the data contract that is absent from the authoritative source or processing output.",
              "Ask Bhalo operational trust concept.",
              "Ask Bhalo does not impute missing electricity demand. Document the gap.",
              "quality", "Ask Bhalo"),
        _term("product_health", "Product Health", "Product Health",
              "Whether consumers can reliably use the currently published data product contract given source, pipeline, dataset, and metric conditions.",
              "Ask Bhalo operational trust concept.",
              "Statuses: healthy, degraded, stale, failed, unknown. Distinct from product coverage and product maturity. Planned assets never degrade health.",
              "quality", "Ask Bhalo"),
        _term("dataset_health", "Dataset Health", "Dataset Health",
              "Whether a curated data asset satisfies its data contract, including completeness and pipeline success.",
              "Ask Bhalo operational trust concept.",
              "EXPECTED_PARTIAL on an open day does not make a dataset unhealthy.",
              "quality", "Ask Bhalo"),
        _term("metric_health", "Metric Health", "Metric Health",
              "Whether a certified or validated metric is currently calculable from trustworthy upstream inputs.",
              "Ask Bhalo operational trust concept.",
              "Propagates from active required upstream datasets; planned or related sources do not by themselves make a metric untrustworthy.",
              "quality", "Ask Bhalo"),
        _term("product_maturity", "Product Maturity", "Product Maturity",
              "Readiness of the published product contract: DRAFT, ALPHA, BETA, GA, or DEPRECATED.",
              "Ask Bhalo product governance.",
              "Ontario Electricity Demand is BETA. Maturity is not health.",
              "quality", "Ask Bhalo"),
        _term("product_coverage", "Product Coverage", "Product Coverage",
              "How much of the product's intended scope is implemented: MINIMAL, BASELINE, PARTIAL, EXTENDED, TARGET_COMPLETE.",
              "Ask Bhalo product governance.",
              "Current BETA coverage is BASELINE (hourly actuals plus derived actual-demand metrics). Coverage is not health.",
              "quality", "Ask Bhalo"),
        _term("dependency_lifecycle", "Dependency Lifecycle", "Dependency Lifecycle",
              "Whether a product-source relationship is PLANNED, ACTIVE, or DEPRECATED for the current contract.",
              "Ask Bhalo product governance.",
              "A planned PRIMARY source does not affect current product health until activated.",
              "quality", "Ask Bhalo"),
    ]
    return {spec["slug"]: _upsert_term(session, spec) for spec in specs}


def _term(slug, term, preferred, business, source_def, canonical, subdomain, authority):
    return {
        "slug": slug,
        "term": term,
        "preferred_term": preferred,
        "definition": business,
        "business_definition": business,
        "technical_definition": canonical,
        "source_definition": source_def,
        "canonical_definition": canonical,
        "domain": "energy",
        "subdomain": subdomain,
        "jurisdiction": "ontario",
        "source_authority": authority,
        "status": "active",
        "owner": OWNER,
        "steward": STEWARD,
    }


def _seed_term_relations(session: Session, terms: dict[str, GlossaryTerm]) -> None:
    pairs = [
        ("load", "ontario_demand", "CLOSE", "Load is often used loosely; Ontario Demand is the governed actual."),
        ("electricity_demand", "ontario_demand", "BROADER", None),
        ("electricity_demand", "market_demand", "BROADER", None),
        ("ontario_demand", "market_demand", "RELATED", "Market Demand typically includes Ontario Demand plus exports."),
        ("electricity_consumption", "ontario_demand", "RELATED", "Different quantity and grain; not interchangeable."),
        ("peak_demand", "ontario_demand", "NARROWER", "Peak is an aggregation of demand."),
        ("system_demand", "ontario_demand", "CLOSE", "Operationally related; tariff peak is a distinct series."),
        ("forecast_demand", "ontario_demand", "RELATED", "Forecast versus actual."),
        ("day_ahead_demand", "forecast_demand", "NARROWER", None),
        ("pre_dispatch_demand", "forecast_demand", "NARROWER", None),
        ("real_time_demand", "ontario_demand", "EXACT", "Real-time totals are the operational actual for Ontario Demand."),
        ("hourly_demand", "ontario_demand", "RELATED", None),
        ("industrial_load", "ontario_demand", "RELATED", "Component context."),
        ("exports", "market_demand", "RELATED", None),
        ("forward_sortation_area", "electricity_consumption", "RELATED", None),
        ("locational_marginal_price", "ontario_zonal_price", "RELATED", "OZP is zonal; LMP is locational."),
        ("operating_reserve", "available_energy", "RELATED", None),
        ("source_lag", "processing_lag", "RELATED", "Publisher delay versus Ask Bhalo delay."),
        ("expected_partial_period", "data_completeness", "NARROWER", None),
        ("missing_observation", "data_completeness", "NARROWER", None),
        ("closed_reporting_period", "data_completeness", "RELATED", None),
        ("data_freshness", "processing_lag", "RELATED", None),
        ("product_health", "dataset_health", "RELATED", None),
        ("metric_health", "product_health", "RELATED", None),
        ("product_maturity", "product_health", "RELATED", "Maturity is contract readiness; health is operational trust."),
        ("product_coverage", "product_health", "RELATED", "Coverage is scope implemented; health is whether the published contract is usable."),
        ("dependency_lifecycle", "product_health", "RELATED", None),
    ]
    # abbreviations as additional terms pointing at preferred
    abbrev_specs = [
        ("fsa", "FSA", "Forward Sortation Area", "forward_sortation_area", "ABBREVIATION"),
        ("lmp", "LMP", "Locational Marginal Price", "locational_marginal_price", "ABBREVIATION"),
        ("ozp", "OZP", "Ontario Zonal Price", "ontario_zonal_price", "ABBREVIATION"),
        ("or", "OR", "Operating Reserve", "operating_reserve", "ABBREVIATION"),
        ("ontario_load", "Ontario Load", "Ontario Demand", "ontario_demand", "LEGACY_TERM"),
        ("power_demand", "Power Demand", "Electricity Demand", "electricity_demand", "CLOSE"),
    ]
    for slug, term, preferred, target, rel in abbrev_specs:
        row = _upsert_term(
            session,
            _term(slug, term, preferred, f"See {preferred}.", f"Alias/abbreviation used in industry or IESO prose.", f"Resolves to {preferred} with relation {rel}. Not automatically identical in every context.", "alias", "Ask Bhalo"),
        )
        terms[slug] = row
        pairs.append((slug, target, rel, None))

    for src, dst, rel, notes in pairs:
        if src not in terms or dst not in terms:
            continue
        exists = session.scalar(
            select(TermRelation).where(
                TermRelation.from_term_id == terms[src].id,
                TermRelation.to_term_id == terms[dst].id,
                TermRelation.relation_type == rel,
            )
        )
        if exists is None:
            session.add(
                TermRelation(
                    from_term_id=terms[src].id,
                    to_term_id=terms[dst].id,
                    relation_type=rel,
                    notes=notes,
                )
            )


def _seed_canonical_elements(session: Session) -> dict[str, CanonicalDataElement]:
    specs = [
        ("electricity_demand", "Electricity demand", "Power required to serve load, MW.", "number", "MW"),
        ("market_demand", "Market demand", "IESO market demand including exports, MW.", "number", "MW"),
        ("electricity_consumption", "Electricity consumption", "End-use energy, typically kWh.", "number", "kWh"),
        ("forecast_demand", "Forecast demand", "Projected demand for a target interval, MW.", "number", "MW"),
        ("available_energy", "Available energy", "Available energy in totals reports.", "number", "MW"),
        ("operating_reserve_requirement", "Operating reserve requirement", "OR required, MW.", "number", "MW"),
        ("system_losses", "System losses", "Grid losses in totals reports.", "number", "MW"),
        ("generator_output", "Generator output", "Facility energy output.", "number", "MW"),
        ("generator_capability", "Generator capability", "Facility capability or VG forecast.", "number", "MW"),
        ("energy_price", "Energy price", "Price of energy.", "number", "$/MWh"),
        ("hour_ending", "Hour ending", "IESO hour-ending 1–24.", "integer", None),
        ("market_date", "Market date", "IESO market date.", "date", None),
    ]
    out = {}
    for slug, name, desc, dtype, unit in specs:
        row = session.scalar(select(CanonicalDataElement).where(CanonicalDataElement.slug == slug))
        if row is None:
            row = CanonicalDataElement(
                slug=slug,
                display_name=name,
                description=desc,
                canonical_data_type=dtype,
                unit=unit,
                domain="energy",
                status="active",
            )
            session.add(row)
            session.flush()
        out[slug] = row
    return out


def _seed_metrics(session: Session, terms: dict[str, GlossaryTerm]) -> None:
    metrics = [
        {
            "slug": "ontario_electricity_demand",
            "display_name": "Ontario Demand MW",
            "metric_name": "Ontario Demand MW",
            "certification_status": "certified",
            "source_metric": True,
            "derived_metric": False,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "source",
            "formula": "source field Ontario Demand (MW); no conversion",
            "api_endpoint": "/api/v1/energy/ontario/demand/hourly",
            "business_definition": terms["ontario_demand"].business_definition,
            "technical_definition": terms["ontario_demand"].canonical_definition,
            "subdomain": "demand",
            "known_limitations": "EST year-round hours. Ontario-wide only.",
        },
        {
            "slug": "market_demand",
            "display_name": "Market Demand MW",
            "metric_name": "Market Demand MW",
            "certification_status": "certified",
            "source_metric": True,
            "derived_metric": False,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "source",
            "formula": "source field Market Demand (MW)",
            "api_endpoint": "/api/v1/energy/ontario/demand/hourly",
            "business_definition": terms["market_demand"].business_definition,
            "technical_definition": terms["market_demand"].canonical_definition,
            "subdomain": "demand",
        },
        {
            "slug": "daily_peak_demand",
            "display_name": "Daily Peak Demand MW",
            "metric_name": "Daily Peak Demand MW",
            "certification_status": "validated",
            "source_metric": False,
            "derived_metric": True,
            "time_grain": "daily",
            "geographic_grain": "province",
            "aggregation_type": "max",
            "calculation_type": "derived",
            "formula": "max(ontario_demand_mw) over market_date",
            "api_endpoint": "/api/v1/energy/ontario/demand/daily",
            "business_definition": "Highest hourly Ontario Demand during the market date.",
            "technical_definition": "Maximum of certified hourly Ontario Demand MW for the date.",
            "subdomain": "demand",
        },
        {
            "slug": "daily_minimum_demand",
            "display_name": "Daily Minimum Demand MW",
            "metric_name": "Daily Minimum Demand MW",
            "certification_status": "validated",
            "source_metric": False,
            "derived_metric": True,
            "time_grain": "daily",
            "geographic_grain": "province",
            "aggregation_type": "min",
            "calculation_type": "derived",
            "formula": "min(ontario_demand_mw) over market_date",
            "api_endpoint": "/api/v1/energy/ontario/demand/daily",
            "business_definition": "Lowest hourly Ontario Demand during the market date.",
            "technical_definition": "Minimum of certified hourly Ontario Demand MW for the date.",
            "subdomain": "demand",
        },
        {
            "slug": "daily_average_demand",
            "display_name": "Daily Average Demand MW",
            "metric_name": "Daily Average Demand MW",
            "certification_status": "validated",
            "source_metric": False,
            "derived_metric": True,
            "time_grain": "daily",
            "geographic_grain": "province",
            "aggregation_type": "mean",
            "calculation_type": "derived",
            "formula": "mean(ontario_demand_mw) over market_date",
            "api_endpoint": "/api/v1/energy/ontario/demand/daily",
            "business_definition": "Arithmetic mean of hourly Ontario Demand on the market date.",
            "technical_definition": "Unweighted mean of hourly MW; not energy-weighted.",
            "subdomain": "demand",
        },
        {
            "slug": "daily_load_factor",
            "display_name": "Daily Load Factor",
            "metric_name": "Daily Load Factor",
            "certification_status": "validated",
            "source_metric": False,
            "derived_metric": True,
            "time_grain": "daily",
            "geographic_grain": "province",
            "aggregation_type": "ratio",
            "calculation_type": "derived",
            "formula": "daily_average_demand / daily_peak_demand",
            "api_endpoint": "/api/v1/energy/ontario/demand/daily",
            "business_definition": "Ratio of average to peak Ontario Demand on a market date.",
            "technical_definition": "avg_mw / peak_mw. Undefined if peak is 0. Not published by IESO as a field.",
            "subdomain": "demand",
        },
        {
            "slug": "monthly_peak_demand",
            "display_name": "Monthly Peak Demand MW",
            "metric_name": "Monthly Peak Demand MW",
            "certification_status": "validated",
            "derived_metric": True,
            "source_metric": False,
            "time_grain": "monthly",
            "geographic_grain": "province",
            "aggregation_type": "max",
            "calculation_type": "derived",
            "formula": "max(ontario_demand_mw) over calendar month",
            "api_endpoint": "/api/v1/energy/ontario/demand/monthly",
            "business_definition": "Highest hourly Ontario Demand in the calendar month.",
            "technical_definition": "Distinct from IESO transmission-tariff peak series until that source is ingested.",
            "subdomain": "demand",
        },
        {
            "slug": "annual_peak_demand",
            "display_name": "Annual Peak Demand MW",
            "metric_name": "Annual Peak Demand MW",
            "certification_status": "validated",
            "derived_metric": True,
            "source_metric": False,
            "time_grain": "annual",
            "geographic_grain": "province",
            "aggregation_type": "max",
            "calculation_type": "derived",
            "formula": "max(ontario_demand_mw) over calendar year",
            "api_endpoint": "/api/v1/energy/ontario/demand/annual",
            "business_definition": "Highest hourly Ontario Demand in the calendar year.",
            "technical_definition": "From hourly actuals, not tariff peak reports.",
            "subdomain": "demand",
        },
        {
            "slug": "demand_growth_yoy_pct",
            "display_name": "Demand Growth YoY %",
            "metric_name": "Demand Growth YoY %",
            "certification_status": "validated",
            "derived_metric": True,
            "source_metric": False,
            "time_grain": "annual",
            "geographic_grain": "province",
            "aggregation_type": "pct_change",
            "calculation_type": "derived",
            "formula": "(avg_year - avg_prior_year) / avg_prior_year",
            "api_endpoint": "/api/v1/energy/ontario/demand/annual",
            "business_definition": "Year-over-year change in average hourly Ontario Demand.",
            "technical_definition": "Null when prior year is absent. Uses average MW, not peak, unless specified.",
            "subdomain": "demand",
        },
        {
            "slug": "day_ahead_forecast_demand",
            "display_name": "Day-Ahead Forecast Demand MW",
            "metric_name": "Day-Ahead Forecast Demand MW",
            "certification_status": "draft",
            "source_metric": True,
            "derived_metric": False,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "aggregation_type": "as_published",
            "calculation_type": "source",
            "formula": "Day-ahead Totals expected load once ingested; not yet computed",
            "business_definition": terms["day_ahead_demand"].business_definition,
            "technical_definition": "Requires forecast_issue_timestamp and target_timestamp. Not interchangeable with actuals.",
            "subdomain": "forecast",
            "known_limitations": "Source catalogued, not ingested in Increment 02.",
        },
        {
            "slug": "predispatch_forecast_demand",
            "display_name": "Pre-Dispatch Forecast Demand MW",
            "metric_name": "Pre-Dispatch Forecast Demand MW",
            "certification_status": "draft",
            "source_metric": True,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "calculation_type": "source",
            "formula": "Pre-dispatch Totals expected load once ingested; not yet computed",
            "business_definition": terms["pre_dispatch_demand"].business_definition,
            "technical_definition": "Forecast; not an actual.",
            "subdomain": "forecast",
            "known_limitations": "Source catalogued, not ingested in Increment 02.",
        },
        {
            "slug": "day_ahead_forecast_error_mw",
            "display_name": "Day-Ahead Forecast Error MW",
            "metric_name": "Day-Ahead Forecast Error MW",
            "certification_status": "draft",
            "derived_metric": True,
            "source_metric": False,
            "time_grain": "hourly",
            "geographic_grain": "province",
            "calculation_type": "derived",
            "formula": "forecast_mw - actual_ontario_demand_mw (sign convention documented at ingest)",
            "business_definition": "Difference between day-ahead forecast demand and actual Ontario Demand.",
            "technical_definition": "Not calculated until forecast actuals share a joinable target hour.",
            "subdomain": "forecast",
            "known_limitations": "Blocked until Day-ahead Totals are ingested and semantically validated.",
        },
        {
            "slug": "day_ahead_forecast_error_pct",
            "display_name": "Day-Ahead Forecast Error %",
            "metric_name": "Day-Ahead Forecast Error %",
            "certification_status": "draft",
            "derived_metric": True,
            "formula": "(forecast_mw - actual_mw) / actual_mw",
            "time_grain": "hourly",
            "geographic_grain": "province",
            "calculation_type": "derived",
            "business_definition": "Percent day-ahead forecast error versus actual Ontario Demand.",
            "technical_definition": "Undefined when actual is 0. Not computed in Increment 02.",
            "subdomain": "forecast",
        },
        {
            "slug": "predispatch_forecast_error_mw",
            "display_name": "Pre-Dispatch Forecast Error MW",
            "metric_name": "Pre-Dispatch Forecast Error MW",
            "certification_status": "draft",
            "derived_metric": True,
            "formula": "predispatch_forecast_mw - actual_ontario_demand_mw",
            "time_grain": "hourly",
            "geographic_grain": "province",
            "calculation_type": "derived",
            "business_definition": "Difference between pre-dispatch forecast and actual Ontario Demand.",
            "technical_definition": "Not calculated until Pre-dispatch Totals are ingested.",
            "subdomain": "forecast",
        },
        {
            "slug": "predispatch_forecast_error_pct",
            "display_name": "Pre-Dispatch Forecast Error %",
            "metric_name": "Pre-Dispatch Forecast Error %",
            "certification_status": "draft",
            "derived_metric": True,
            "formula": "(predispatch_forecast_mw - actual_mw) / actual_mw",
            "time_grain": "hourly",
            "geographic_grain": "province",
            "calculation_type": "derived",
            "business_definition": "Percent pre-dispatch forecast error versus actual Ontario Demand.",
            "technical_definition": "Not computed in Increment 02.",
            "subdomain": "forecast",
        },
        {
            "slug": "fsa_electricity_consumption",
            "display_name": "FSA Electricity Consumption kWh",
            "metric_name": "FSA Electricity Consumption kWh",
            "certification_status": "draft",
            "source_metric": True,
            "time_grain": "hourly",
            "geographic_grain": "fsa",
            "calculation_type": "source",
            "formula": "IESO Hourly Electricity Consumption Data kWh by FSA",
            "business_definition": terms["electricity_consumption"].business_definition,
            "technical_definition": "kWh, FSA grain, residential and small GS <50 kW only. Not Ontario Demand MW.",
            "subdomain": "consumption",
            "known_limitations": "Catalogued, not ingested. Different universe than system demand.",
        },
        {
            "slug": "industrial_load_by_sector",
            "display_name": "Industrial Load by Sector",
            "metric_name": "Industrial Load by Sector",
            "certification_status": "draft",
            "source_metric": True,
            "time_grain": "monthly",
            "geographic_grain": "province",
            "calculation_type": "source",
            "formula": "Industrial Load by Sector Report as published",
            "business_definition": terms["industrial_load"].business_definition,
            "technical_definition": "NAICS attribution is approximate per IESO disclaimer.",
            "subdomain": "demand",
        },
        {
            "slug": "monthly_load_factor",
            "display_name": "Monthly Load Factor",
            "metric_name": "Monthly Load Factor",
            "certification_status": "validated",
            "derived_metric": True,
            "formula": "monthly_average_ontario_demand_mw / monthly_peak_ontario_demand_mw",
            "time_grain": "monthly",
            "geographic_grain": "province",
            "calculation_type": "derived",
            "api_endpoint": "/api/v1/energy/ontario/demand/monthly",
            "business_definition": "Ratio of monthly average to monthly peak Ontario Demand.",
            "technical_definition": "From hourly actuals aggregation, not tariff peaks.",
            "subdomain": "demand",
        },
    ]
    for spec in metrics:
        row = session.scalar(select(Metric).where(Metric.slug == spec["slug"]))
        payload = {
            "display_name": spec["display_name"],
            "description": spec.get("business_definition") or spec["display_name"],
            "unit": "ratio" if "load_factor" in spec["slug"] or spec["slug"].endswith("_pct") else ("kilowatt_hour" if "consumption" in spec["slug"] else "megawatt"),
            "unit_symbol": "" if "load_factor" in spec["slug"] else ("%" if spec["slug"].endswith("_pct") else ("kWh" if "consumption" in spec["slug"] else "MW")),
            "measure_type": "ratio" if "load_factor" in spec["slug"] or spec["slug"].endswith("_pct") else "power" if "consumption" not in spec["slug"] else "energy",
            "aggregation_behavior": spec.get("aggregation_type") or "as_published",
            "frequency": spec.get("time_grain") or "hourly",
            "domain": "energy",
            "methodology": spec.get("formula") or spec.get("technical_definition") or "",
            "source_definition": spec.get("technical_definition") or "",
            "owner": OWNER,
            "active": spec.get("certification_status") != "deprecated",
        }
        payload.update({k: spec[k] for k in spec if k not in {"slug"} and hasattr(Metric, k)})
        if row is None:
            row = Metric(slug=spec["slug"], **{k: v for k, v in payload.items()})
            session.add(row)
            session.flush()
        else:
            for key, value in payload.items():
                if hasattr(row, key) and value is not None:
                    setattr(row, key, value)


def _seed_demand_dictionary(session: Session, elements: dict[str, CanonicalDataElement]) -> None:
    dataset = session.scalar(select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand"))
    if dataset is None:
        dataset = session.scalar(select(SourceDataset).where(SourceDataset.identity_key == "ieso:dir:Demand"))
    if dataset is None:
        return
    fields = [
        {
            "source_field_name": "Date",
            "canonical_field_name": "market_date",
            "display_name": "Market date",
            "description": "IESO market date (YYYY-MM-DD).",
            "physical_data_type": "string",
            "canonical_data_type": "date",
            "nullable": False,
            "grain": "one value per hourly row",
            "example_value": "2025-01-01",
            "source_definition": "IESO Date column.",
            "canonical_definition": "Market date in the IESO hour-ending convention.",
            "is_key": True,
            "is_dimension": True,
            "quality_criticality": "critical",
            "canonical": "market_date",
        },
        {
            "source_field_name": "Hour",
            "canonical_field_name": "hour_ending",
            "display_name": "Hour ending",
            "description": "Hour ending 1–24.",
            "physical_data_type": "integer",
            "canonical_data_type": "integer",
            "nullable": False,
            "grain": "one value per hourly row",
            "example_value": "1",
            "source_definition": "IESO Hour column.",
            "canonical_definition": "EST year-round hour ending.",
            "is_key": True,
            "is_dimension": True,
            "quality_criticality": "critical",
            "canonical": "hour_ending",
        },
        {
            "source_field_name": "Ontario Demand",
            "canonical_field_name": "ontario_demand_mw",
            "display_name": "Ontario Demand",
            "description": "Ontario Demand in MW.",
            "physical_data_type": "integer",
            "canonical_data_type": "number",
            "unit": "MW",
            "nullable": False,
            "grain": "one Ontario market hour",
            "example_value": "13887",
            "source_definition": "IESO Ontario Demand column.",
            "canonical_definition": "Canonical electricity_demand for Ontario actuals.",
            "is_measure": True,
            "quality_criticality": "critical",
            "canonical": "electricity_demand",
        },
        {
            "source_field_name": "Market Demand",
            "canonical_field_name": "market_demand_mw",
            "display_name": "Market Demand",
            "description": "Market Demand in MW.",
            "physical_data_type": "integer",
            "canonical_data_type": "number",
            "unit": "MW",
            "nullable": False,
            "grain": "one Ontario market hour",
            "example_value": "17247",
            "source_definition": "IESO Market Demand column.",
            "canonical_definition": "Canonical market_demand.",
            "is_measure": True,
            "quality_criticality": "critical",
            "canonical": "market_demand",
        },
    ]
    for spec in fields:
        canonical_slug = spec.pop("canonical")
        row, _status = register_source_field(
            session,
            source_dataset_id=dataset.id,
            spec=spec,
            canonical_element=elements[canonical_slug],
            mapping_type="exact",
        )
    dataset.productization_status = "productized"
    dataset.data_grain = "one Ontario market hour"
    dataset.geographic_coverage = "Ontario"


def _seed_product_family(session: Session) -> ProductFamily | None:
    domain = session.scalar(select(ProductDomain).where(ProductDomain.slug == "energy-utilities"))
    if domain is None:
        domain = ProductDomain(
            slug="energy-utilities",
            name="Energy & Utilities",
            description="Canadian energy and utilities data products.",
        )
        session.add(domain)
        session.flush()
    else:
        domain.name = "Energy & Utilities"

    family = session.scalar(select(ProductFamily).where(ProductFamily.slug == "ontario-demand-consumption"))
    if family is None:
        family = ProductFamily(
            slug="ontario-demand-consumption",
            name="Ontario Demand & Consumption",
            description=(
                "Taxonomy family for Ontario electricity demand, consumption, industrial load, "
                "and transmission peak series. Only released members are commercial data products."
            ),
            domain_id=domain.id,
        )
        session.add(family)
        session.flush()
    else:
        family.domain_id = domain.id
        family.name = "Ontario Demand & Consumption"

    product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    members = [
        {
            "planned_slug": "energy.ontario.electricity_demand",
            "planned_name": "Ontario Electricity Demand",
            "member_status": "released",
            "data_product_id": product.id if product else None,
            "description": "Hourly Ontario and market demand actuals with derived daily/monthly/annual metrics.",
            "notes": "Current BETA released member of this family.",
        },
        {
            "planned_slug": "energy.ontario.electricity_consumption",
            "planned_name": "Ontario Electricity Consumption",
            "member_status": "potential",
            "data_product_id": None,
            "description": "FSA-grain residential and small GS <50 kW consumption (kWh). Not system demand.",
            "notes": "Taxonomy placeholder. Not a commercial product in Increment 02.1.",
        },
        {
            "planned_slug": "energy.ontario.industrial_load",
            "planned_name": "Ontario Industrial Load",
            "member_status": "potential",
            "data_product_id": None,
            "description": "Monthly industrial load by sector. Approximate attribution.",
            "notes": "Taxonomy placeholder. Not a commercial product in Increment 02.1.",
        },
        {
            "planned_slug": "energy.ontario.transmission_peak_demand",
            "planned_name": "Ontario Transmission Peak Demand",
            "member_status": "potential",
            "data_product_id": None,
            "description": "Transmission tariff peak system demand, preliminary and final.",
            "notes": "Taxonomy placeholder. Not a commercial product in Increment 02.1.",
        },
    ]
    for spec in members:
        row = session.scalar(
            select(ProductFamilyMember).where(
                ProductFamilyMember.family_id == family.id,
                ProductFamilyMember.planned_slug == spec["planned_slug"],
            )
        )
        if row is None:
            session.add(ProductFamilyMember(family_id=family.id, **spec))
        else:
            for key, value in spec.items():
                setattr(row, key, value)
    if product is not None:
        product.product_family_id = family.id
    return family


def _source_link_spec(dataset: SourceDataset) -> dict:
    name = f"{dataset.slug} {dataset.name}".lower()
    if "real-time totals" in name or "realtime_totals" in name:
        return {
            "role": "PRIMARY",
            "dependency_lifecycle": "PLANNED",
            "required_for_current_release": False,
            "relationship_kind": "DEPENDENCY",
            "notes": "Intended operational actuals source. Activate through a product-version change when ingested.",
        }
    if dataset.slug == "hourly_ontario_market_demand":
        return {
            "role": "HISTORICAL",
            "dependency_lifecycle": "ACTIVE",
            "required_for_current_release": True,
            "relationship_kind": "DEPENDENCY",
            "notes": "Active source for the published BETA actual-demand contract.",
        }
    if "day-ahead totals" in name:
        return {
            "role": "SUPPORTING",
            "dependency_lifecycle": "PLANNED",
            "required_for_current_release": False,
            "relationship_kind": "DEPENDENCY",
            "notes": "Future product scope: day-ahead forecasts.",
        }
    if "pre-dispatch totals" in name:
        return {
            "role": "SUPPORTING",
            "dependency_lifecycle": "PLANNED",
            "required_for_current_release": False,
            "relationship_kind": "DEPENDENCY",
            "notes": "Future product scope: pre-dispatch forecasts.",
        }
    if "hourly electricity consumption" in name or "consumption" in dataset.slug:
        return {
            "role": "OPTIONAL",
            "dependency_lifecycle": "PLANNED",
            "required_for_current_release": False,
            "relationship_kind": "RELATED",
            "notes": "Related family concept (Ontario Electricity Consumption). Not required for current Demand BETA.",
        }
    if "industrial load" in name:
        return {
            "role": "OPTIONAL",
            "dependency_lifecycle": "PLANNED",
            "required_for_current_release": False,
            "relationship_kind": "RELATED",
            "notes": "Related family concept (Ontario Industrial Load). Not required for current Demand BETA.",
        }
    if "peak system demand" in name or "transmission_tariff_peak" in name:
        return {
            "role": "OPTIONAL",
            "dependency_lifecycle": "PLANNED",
            "required_for_current_release": False,
            "relationship_kind": "RELATED",
            "notes": "Related family concept (Ontario Transmission Peak Demand). Not required for current Demand BETA.",
        }
    if "1994" in name:
        return {
            "role": "HISTORICAL",
            "dependency_lifecycle": "PLANNED",
            "required_for_current_release": False,
            "relationship_kind": "DEPENDENCY",
            "notes": "Pre-2002 historical continuation. Not required for the current live actuals contract.",
        }
    return {
        "role": "HISTORICAL",
        "dependency_lifecycle": "PLANNED",
        "required_for_current_release": False,
        "relationship_kind": "DEPENDENCY",
        "notes": "Catalogued historical or alternate series. Not required for current BETA.",
    }


def _compose_demand_product(session: Session, terms, elements) -> None:
    product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    if product is None:
        return
    product.composition_status = "composed"
    product.grain = "composed: multiple curated assets with distinct grains"
    product.contract_path = "docs/data-products/ontario-electricity-demand/data-product.yaml"
    product.product_maturity = "BETA"
    product.product_coverage = "BASELINE"
    product.product_status = "beta"
    product.current_release_scope = CURRENT_RELEASE_SCOPE
    product.description = (
        "BETA Ontario electricity demand product. Current published scope is hourly Ontario and "
        "market demand actuals plus derived daily, monthly, and annual actual-demand metrics. "
        "Day-ahead and pre-dispatch forecasts are future scope. FSA consumption, industrial load, "
        "and transmission tariff peaks are related family concepts, not required dependencies of this release."
    )

    assets = [
        {
            "slug": "energy_ontario_system_demand_hourly",
            "name": "System Demand Actuals",
            "description": "Hourly Ontario and Market Demand actuals. Current published contract asset.",
            "grain": "one Ontario market hour",
            "measurement_type": "ACTUAL",
            "physical_table": "cur_energy_electricity_demand_hourly",
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/system-demand-hourly.yaml",
            "status": "published",
            "lifecycle": "ACTIVE",
            "in_current_contract": True,
            "health_status": "healthy",
            "reporting_frequency": "hourly",
            "expected_publication_delay_hours": 24.0,
            "expected_complete_after_hours": 36.0,
            "market_timezone": "EST",
            "reporting_calendar": "ieso_hour_ending_1_24",
            "partial_period_policy": "expected_partial_after_source_frontier",
            "historical_completeness_policy": "flag_missing_closed_hours",
        },
        {
            "slug": "energy_ontario_demand_forecast_dayahead_hourly",
            "name": "Demand Forecasts — Day-Ahead",
            "description": "Day-ahead expected load by target market hour. Future product scope; not in current BETA contract.",
            "grain": "forecast issue/run × target market hour",
            "measurement_type": "FORECAST",
            "physical_table": None,
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/dayahead-demand-forecast.yaml",
            "status": "planned",
            "lifecycle": "PLANNED",
            "in_current_contract": False,
            "health_status": "unknown",
        },
        {
            "slug": "energy_ontario_demand_forecast_predispatch_hourly",
            "name": "Demand Forecasts — Pre-Dispatch",
            "description": "Pre-dispatch expected load by target market hour. Future product scope; not in current BETA contract.",
            "grain": "forecast issue/run × target market hour",
            "measurement_type": "FORECAST",
            "physical_table": None,
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/predispatch-demand-forecast.yaml",
            "status": "planned",
            "lifecycle": "PLANNED",
            "in_current_contract": False,
            "health_status": "unknown",
        },
        {
            "slug": "energy_ontario_consumption_fsa_hourly",
            "name": "FSA Consumption",
            "description": "Residential and small GS <50 kW consumption kWh by FSA. Related family concept; not a Demand BETA dependency.",
            "grain": "FSA × hour",
            "measurement_type": "ACTUAL",
            "physical_table": None,
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/fsa-consumption.yaml",
            "status": "planned",
            "lifecycle": "PLANNED",
            "in_current_contract": False,
            "health_status": "unknown",
        },
        {
            "slug": "energy_ontario_industrial_load_monthly",
            "name": "Industrial Demand",
            "description": "Monthly industrial load by NAICS sector. Related family concept; not a Demand BETA dependency.",
            "grain": "industry sector × reporting month",
            "measurement_type": "ACTUAL",
            "physical_table": None,
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/industrial-load.yaml",
            "status": "planned",
            "lifecycle": "PLANNED",
            "in_current_contract": False,
            "health_status": "unknown",
        },
        {
            "slug": "energy_ontario_peak_system_demand_monthly",
            "name": "Peak System Demand",
            "description": "Transmission tariff peak system demand. Related family concept; not a Demand BETA dependency.",
            "grain": "reporting month (with preliminary/final status)",
            "measurement_type": "PRELIMINARY",
            "physical_table": None,
            "contract_path": "docs/data-products/ontario-electricity-demand/contracts/peak-system-demand.yaml",
            "status": "planned",
            "lifecycle": "PLANNED",
            "in_current_contract": False,
            "health_status": "unknown",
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

    datasets = {row.slug: row for row in session.scalars(select(SourceDataset)).all()}

    def find_ds(*needles: str) -> SourceDataset | None:
        for row in datasets.values():
            blob = f"{row.slug} {row.name}".lower()
            if all(n in blob for n in needles):
                return row
        return None

    resolved = [
        find_ds("real-time totals") or find_ds("realtime_totals"),
        datasets.get("hourly_ontario_market_demand") or find_ds("2002"),
        find_ds("day-ahead totals"),
        find_ds("pre-dispatch totals"),
        find_ds("hourly electricity consumption"),
        find_ds("industrial load"),
        find_ds("peak system demand final"),
        find_ds("peak system demand preliminary"),
        find_ds("1994-2002") or find_ds("1994"),
        datasets.get("hourly_ontario_and_market_demand_2002_present"),
    ]
    metric_by_slug = {m.slug: m for m in session.scalars(select(Metric)).all()}
    seen_ids = set()
    for dataset in resolved:
        if dataset is None or dataset.id in seen_ids:
            continue
        seen_ids.add(dataset.id)
        spec = _source_link_spec(dataset)
        role = spec["role"]
        existing = session.scalar(
            select(DataProductSource).where(
                DataProductSource.data_product_id == product.id,
                DataProductSource.source_dataset_id == dataset.id,
            )
        )
        if existing is None:
            session.add(
                DataProductSource(
                    data_product_id=product.id,
                    source_dataset_id=dataset.id,
                    role=role,
                    dependency_lifecycle=spec["dependency_lifecycle"],
                    required_for_current_release=spec["required_for_current_release"],
                    relationship_kind=spec["relationship_kind"],
                    notes=spec["notes"],
                )
            )
        else:
            existing.role = role
            existing.dependency_lifecycle = spec["dependency_lifecycle"]
            existing.required_for_current_release = spec["required_for_current_release"]
            existing.relationship_kind = spec["relationship_kind"]
            existing.notes = spec["notes"]
        if dataset.slug == "hourly_ontario_market_demand":
            dataset.productization_status = "productized"
        elif role == "PRIMARY":
            dataset.productization_status = "ingestion_ready"
        elif dataset.productization_status not in {
            "productized",
            "ingestion_ready",
            "ingesting",
            "raw_available",
            "standardized",
            "governed",
        }:
            dataset.productization_status = "catalogued"
        _prio(session, dataset.id, role)
        metric_slug = "ontario_electricity_demand"
        if "consumption" in dataset.slug or "consumption" in dataset.name.lower():
            metric_slug = "fsa_electricity_consumption"
        elif "industrial" in dataset.name.lower():
            metric_slug = "industrial_load_by_sector"
        elif "day-ahead" in dataset.name.lower():
            metric_slug = "day_ahead_forecast_demand"
        elif "pre-dispatch" in dataset.name.lower():
            metric_slug = "predispatch_forecast_demand"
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
        if coverage is None:
            session.add(
                CoverageMatrixRow(
                    data_product_id=product.id,
                    source_dataset_id=dataset.id,
                    metric_id=metric.id,
                    role=role,
                    dependency_lifecycle=spec["dependency_lifecycle"],
                    required_for_current_release=spec["required_for_current_release"],
                    relationship_kind=spec["relationship_kind"],
                    notes=spec["notes"],
                )
            )
        else:
            coverage.role = role
            coverage.dependency_lifecycle = spec["dependency_lifecycle"]
            coverage.required_for_current_release = spec["required_for_current_release"]
            coverage.relationship_kind = spec["relationship_kind"]
            coverage.notes = spec["notes"]

    for slug, metric in metric_by_slug.items():
        if metric is None:
            continue
        if slug not in CURRENT_RELEASE_METRICS and slug not in {
            "day_ahead_forecast_demand",
            "predispatch_forecast_demand",
            "fsa_electricity_consumption",
            "industrial_load_by_sector",
        }:
            continue
        link = session.scalar(
            select(DataProductMetric).where(
                DataProductMetric.data_product_id == product.id, DataProductMetric.metric_id == metric.id
            )
        )
        in_release = slug in CURRENT_RELEASE_METRICS
        if link is None:
            session.add(
                DataProductMetric(
                    data_product_id=product.id,
                    metric_id=metric.id,
                    in_current_release=in_release,
                )
            )
        else:
            link.in_current_release = in_release

    product.product_health = "unknown"



def _prio(session: Session, dataset_id, role: str) -> None:
    scores = {
        "PRIMARY": dict(customer_relevance=9, product_relevance=10, commercial_potential=8, historical_depth=6, refresh_frequency_score=9, source_stability=8, data_quality_score=8, integration_value=10, semantic_value=10, implementation_complexity=6, maintenance_complexity=5),
        "HISTORICAL": dict(customer_relevance=9, product_relevance=10, commercial_potential=8, historical_depth=10, refresh_frequency_score=7, source_stability=9, data_quality_score=8, integration_value=10, semantic_value=9, implementation_complexity=4, maintenance_complexity=3),
        "SUPPORTING": dict(customer_relevance=7, product_relevance=8, commercial_potential=7, historical_depth=6, refresh_frequency_score=6, source_stability=7, data_quality_score=None, integration_value=8, semantic_value=8, implementation_complexity=7, maintenance_complexity=6),
        "VALIDATION": dict(customer_relevance=6, product_relevance=7, commercial_potential=5, historical_depth=7, refresh_frequency_score=4, source_stability=8, data_quality_score=None, integration_value=7, semantic_value=7, implementation_complexity=6, maintenance_complexity=5),
        "OPTIONAL": dict(customer_relevance=5, product_relevance=5, commercial_potential=5, historical_depth=5, refresh_frequency_score=4, source_stability=7, data_quality_score=None, integration_value=5, semantic_value=6, implementation_complexity=6, maintenance_complexity=5),
    }
    payload = scores.get(role)
    if not payload:
        return
    numeric = [v for v in payload.values() if isinstance(v, (int, float))]
    weighted = sum(numeric) / len(numeric) if numeric else None
    row = session.get(SourcePrioritization, dataset_id)
    body = {**payload, "weighted_score": weighted, "priority_band": "high" if (weighted or 0) >= 8 else "medium"}
    if row is None:
        session.add(SourcePrioritization(source_dataset_id=dataset_id, **body))
    else:
        for key, value in body.items():
            setattr(row, key, value)


def _edge(session, src_type, src_id, rel, tgt_type, tgt_id, provenance="increment_02_seed"):
    exists = session.scalar(
        select(SemanticEdge).where(
            SemanticEdge.source_entity_type == src_type,
            SemanticEdge.source_entity_id == str(src_id),
            SemanticEdge.relationship_type == rel,
            SemanticEdge.target_entity_type == tgt_type,
            SemanticEdge.target_entity_id == str(tgt_id),
        )
    )
    if exists is None:
        session.add(
            SemanticEdge(
                source_entity_type=src_type,
                source_entity_id=str(src_id),
                relationship_type=rel,
                target_entity_type=tgt_type,
                target_entity_id=str(tgt_id),
                confidence="high",
                relationship_status="active",
                provenance=provenance,
            )
        )


def _seed_graph(session: Session) -> None:
    from data_platform.models.source import Publisher

    ieso = session.scalar(select(Publisher).where(Publisher.slug == "ieso"))
    product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    if ieso is None or product is None:
        return
    for ds in session.scalars(select(SourceDataset).where(SourceDataset.publisher_id == ieso.id)).all():
        _edge(session, "Publisher", ieso.slug, "PUBLISHER_PUBLISHES_DATASET", "SourceDataset", ds.slug)
        if ds.source_category_id:
            _edge(session, "SourceDataset", ds.slug, "DATASET_COVERS_GEOGRAPHY", "Geography", "bhalo:geo:ca:on")
    for link in session.scalars(select(DataProductSource).where(DataProductSource.data_product_id == product.id)).all():
        ds = session.get(SourceDataset, link.source_dataset_id)
        if ds:
            _edge(session, "SourceDataset", ds.slug, "DATASET_FEEDS_PRODUCT", "DataProduct", product.slug)
            _edge(session, "DataProduct", product.slug, "PRODUCT_CONTAINS_DATASET", "SourceDataset", ds.slug)
            rel = {
                "PRIMARY": "HISTORICAL_CONTINUATION_OF" if ds.slug == "hourly_ontario_market_demand" else None,
            }
    hist = session.scalar(select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand"))
    rt = None
    da = None
    pd = None
    fsa = None
    ind = None
    for ds in session.scalars(select(SourceDataset)).all():
        name = ds.name.lower()
        if "real-time totals" in name:
            rt = ds
        elif "day-ahead totals" in name:
            da = ds
        elif "pre-dispatch totals" in name:
            pd = ds
        elif "hourly electricity consumption" in name:
            fsa = ds
        elif "industrial load" in name:
            ind = ds
    if rt and da:
        _edge(session, "SourceDataset", rt.slug, "ACTUAL_COUNTERPART_OF", "SourceDataset", da.slug)
        _edge(session, "SourceDataset", da.slug, "DATASET_RELATED_TO_DATASET", "SourceDataset", rt.slug)
    if rt and pd:
        _edge(session, "SourceDataset", rt.slug, "ACTUAL_COUNTERPART_OF", "SourceDataset", pd.slug)
    if hist and rt:
        _edge(session, "SourceDataset", hist.slug, "HISTORICAL_CONTINUATION_OF", "SourceDataset", rt.slug)
    if fsa and hist:
        _edge(session, "SourceDataset", fsa.slug, "RELATED_TO", "SourceDataset", hist.slug)
    if ind and hist:
        _edge(session, "SourceDataset", ind.slug, "COMPONENT_CONTEXT_FOR", "SourceDataset", hist.slug)

    for element in session.scalars(select(DataElement)).all():
        ds = session.get(SourceDataset, element.source_dataset_id)
        if ds:
            _edge(session, "SourceDataset", ds.slug, "DATASET_HAS_FIELD", "SourceField", element.canonical_field_name)
            if element.is_measure:
                metric_slug = "ontario_electricity_demand" if "ontario" in element.canonical_field_name else "market_demand"
                _edge(session, "SourceField", element.canonical_field_name, "FIELD_SUPPORTS_METRIC", "Metric", metric_slug)
                _edge(session, "Metric", metric_slug, "METRIC_DERIVED_FROM_FIELD", "SourceField", element.canonical_field_name)
    for mp in session.scalars(select(FieldElementMap)).all():
        de = session.get(DataElement, mp.data_element_id)
        ce = session.get(CanonicalDataElement, mp.canonical_element_id)
        if de and ce:
            _edge(session, "SourceField", de.canonical_field_name, "FIELD_MAPS_TO_ELEMENT", "CanonicalDataElement", ce.slug)
    for ce in session.scalars(select(CanonicalDataElement)).all():
        term_slug = {
            "electricity_demand": "ontario_demand",
            "market_demand": "market_demand",
            "electricity_consumption": "electricity_consumption",
            "forecast_demand": "forecast_demand",
        }.get(ce.slug)
        if term_slug:
            _edge(session, "CanonicalDataElement", ce.slug, "ELEMENT_REPRESENTS_TERM", "GlossaryTerm", term_slug)
    product_metric_ids = {
        row.metric_id
        for row in session.scalars(
            select(DataProductMetric).where(DataProductMetric.data_product_id == product.id)
        ).all()
    }
    for m in session.scalars(select(Metric)).all():
        _edge(session, "Metric", m.slug, "METRIC_APPLIES_TO_GEOGRAPHY", "Geography", "bhalo:geo:ca:on")
        if m.id in product_metric_ids:
            _edge(session, "DataProduct", product.slug, "PRODUCT_EXPOSES_METRIC", "Metric", m.slug)
        if m.api_endpoint:
            _edge(session, "DataProduct", product.slug, "PRODUCT_AVAILABLE_THROUGH_API", "APIEndpoint", m.api_endpoint)
        if m.derived_metric:
            _edge(session, "Metric", m.slug, "METRIC_DERIVED_FROM_METRIC", "Metric", "ontario_electricity_demand")
    _edge(session, "Metric", "daily_peak_demand", "METRIC_RELATED_TO_METRIC", "Metric", "ontario_electricity_demand")
    _edge(session, "Metric", "daily_load_factor", "METRIC_DERIVED_FROM_METRIC", "Metric", "daily_average_demand")
    _edge(session, "Metric", "daily_load_factor", "METRIC_DERIVED_FROM_METRIC", "Metric", "daily_peak_demand")
    _edge(session, "QualityRule", "DQ-DEMAND-006", "QUALITY_RULE_VALIDATES_FIELD", "SourceField", "ontario_demand_mw")
    _edge(session, "QualityRule", "DQ-DEMAND-006", "QUALITY_RULE_VALIDATES_METRIC", "Metric", "ontario_electricity_demand")
    _edge(session, "Transformation", "derive_daily_demand", "TRANSFORMATION_PRODUCES_METRIC", "Metric", "daily_peak_demand")
    _edge(session, "SourceDataset", "hourly_ontario_market_demand", "DATASET_SUPPORTS_METRIC", "Metric", "ontario_electricity_demand")


def _seed_quality_graph(session: Session) -> None:
    product_slug = "energy.ontario.electricity_demand"
    dataset_slug = "hourly_ontario_market_demand"
    for rule_id in [
        "DQ-DEMAND-001",
        "DQ-DEMAND-002",
        "DQ-DEMAND-003",
        "DQ-DEMAND-004",
        "DQ-DEMAND-005",
        "DQ-DEMAND-006",
        "DQ-DEMAND-007",
        "DQ-DEMAND-008",
        "DQ-DEMAND-009",
    ]:
        _edge(session, "QualityRule", rule_id, "QUALITY_RULE_VALIDATES_DATASET", "SourceDataset", dataset_slug, "foundation_audit")
        _edge(session, "QualityRule", rule_id, "QUALITY_RESULT_AFFECTS_PRODUCT", "DataProduct", product_slug, "foundation_audit")
    _edge(session, "QualityRule", "DQ-DEMAND-007", "QUALITY_RULE_VALIDATES_FIELD", "SourceField", "hour_ending", "foundation_audit")
    _edge(session, "CuratedAsset", "energy_ontario_system_demand_hourly", "DATASET_HEALTH_AFFECTS_METRIC", "Metric", "ontario_electricity_demand", "foundation_audit")
    _edge(session, "CuratedAsset", "energy_ontario_system_demand_hourly", "DATASET_HEALTH_AFFECTS_METRIC", "Metric", "market_demand", "foundation_audit")
    _edge(session, "Metric", "ontario_electricity_demand", "METRIC_HEALTH_AFFECTS_PRODUCT", "DataProduct", product_slug, "foundation_audit")
    _edge(session, "Metric", "market_demand", "METRIC_HEALTH_AFFECTS_PRODUCT", "DataProduct", product_slug, "foundation_audit")


def _seed_known_source_gaps(session: Session) -> None:
    """Preserve documented publisher gaps without imputing values."""
    from datetime import date, datetime, timezone

    from data_platform.models.catalog import DataProduct
    from data_platform.models.quality import MissingObservation

    dataset = session.scalar(select(SourceDataset).where(SourceDataset.slug == "hourly_ontario_market_demand"))
    product = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    if dataset is None:
        return
    dataset.reporting_frequency = "hourly"
    dataset.expected_publication_delay_hours = 24.0
    dataset.expected_complete_after_hours = 36.0
    dataset.market_timezone = "EST"
    dataset.reporting_calendar = "ieso_hour_ending_1_24"
    dataset.partial_period_policy = "expected_partial_after_source_frontier"
    dataset.historical_completeness_policy = "flag_missing_closed_hours"
    now = datetime.now(timezone.utc)
    existing = session.scalar(
        select(MissingObservation).where(
            MissingObservation.source_dataset_id == dataset.id,
            MissingObservation.market_date == date(2025, 5, 1),
            MissingObservation.hour_ending == 1,
        )
    )
    notes = (
        "PUB_Demand_2025.csv omits 2025-05-01 HE01. Source row 2884 is 2025-04-30 HE24; "
        "row 2885 is 2025-05-01 HE02. Not a DST artifact. Do not impute the MW value."
    )
    if existing is None:
        session.add(
            MissingObservation(
                source_dataset_id=dataset.id,
                data_product_id=product.id if product else None,
                market_date=date(2025, 5, 1),
                hour_ending=1,
                completeness_state="MISSING",
                root_cause="SOURCE_MISSING",
                quality_origin="SOURCE",
                source_row_context="raw PUB_Demand_2025.csv rows 2884–2885",
                notes=notes,
                first_detected_at=now,
                last_detected_at=now,
            )
        )
    else:
        existing.notes = notes
        existing.root_cause = "SOURCE_MISSING"
        existing.quality_origin = "SOURCE"
