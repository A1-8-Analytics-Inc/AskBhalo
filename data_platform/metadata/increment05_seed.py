"""Increment 05 — OEB Wave 1 commercial SKUs, mappings, and internal assets."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.governance.classifications import DERIVED, PUBLISHED, validate_metric_spec
from data_platform.ingestion.sources.oeb.rrr_fields import FIELD_MAPS, IDENTITY_212, IDENTITY_2141, IDENTITY_2142, IDENTITY_2154, IDENTITY_2155
from data_platform.metadata.increment03_seed import _upsert_metric
from data_platform.metadata.increment033_seed import _upsert_mapping
from data_platform.models.canonical import CanonicalPhysicalAsset, CanonicalProduct, ConsumerProduct, MetricFormula, SourceFieldMapping
from data_platform.models.catalog import ProductDomain, ProductFamily, ProductFamilyMember
from data_platform.models.semantic import SemanticEdge

OWNER = "Ask Bhalo Data Products"
FAMILY = "ontario-electricity-distributor-intelligence"
CATALOGUE_FAMILY = "Ontario Electricity Distributor Intelligence"
ZERO_CAVEAT = (
    "Some OEB-released datasets replace distributor blanks with zero. "
    "A published zero may be a reported zero or a publisher-populated blank (zero_origin = UNKNOWN). "
    "Ask Bhalo retains 0 and does not convert those zeros to NULL."
)

OEB_PRODUCTS = [
    dict(product_code=31, product_id="energy.ontario.electricity_distributor_profile", name="Ontario Electricity Distributor Profile",
         description="Reference/master product for Ontario electricity distributors.",
         published_metrics=None, derived_metrics=None,
         grain="one row per canonical distributor",
         customer_problem="Need a governed reference dataset of Ontario electricity distributors, historical names, and successors.",
         known_limitations="Does not expose the internal resolution queue or alias-governance fields. Service-territory geometry remains current GIS only."),
    dict(product_code=32, product_id="energy.ontario.distributor_customer_connection_intelligence", name="Ontario Distributor Customer & Connection Intelligence",
         description="Verified OEB RRR 2.1.2 customers and connections by generic rate class.",
         published_metrics="total_customers_or_connections",
         derived_metrics="customer_growth_pct,connection_growth_pct,rate_class_mix_pct",
         grain="distributor × reporting year × generic rate class × customers-or-connections",
         customer_problem="Need governed distributor customer and connection counts without treating customers as connections.",
         known_limitations="Customers are not connections. Utility-specific confidential tariff classes are omitted. " + ZERO_CAVEAT),
    dict(product_code=33, product_id="energy.ontario.distributor_demand_consumption_intelligence", name="Ontario Distributor Demand & Consumption Intelligence",
         description="Verified OEB RRR 2.1.5.4 metered consumption (kWh) and demand (kW).",
         published_metrics="metered_consumption_kwh,billing_demand_kw",
         derived_metrics="consumption_mwh,yoy_consumption_growth_pct,yoy_demand_growth_pct,rate_class_consumption_mix_pct",
         grain="distributor × reporting year × generic rate class",
         customer_problem="Need governed distributor consumption and demand in native OEB units, not IESO Ontario Demand.",
         known_limitations="OEB distributor kW is not IESO Ontario Demand MW. Annual kWh is not FSA hourly kWh. " + ZERO_CAVEAT),
    dict(product_code=34, product_id="energy.ontario.distributor_reliability_intelligence", name="Ontario Distributor Reliability Intelligence",
         description="Verified OEB RRR 2.1.4.2 SAIDI, SAIFI, interruption counts. CAIDI is derived.",
         published_metrics="saidi_total,saifi_total,interruption_count",
         derived_metrics="caidi,yoy_saidi_change,yoy_saifi_change,yoy_caidi_change,cause_share_pct",
         grain="distributor × reporting year × cause of interruption",
         customer_problem="Need governed distributor reliability indicators without equating them to IESO system reliability.",
         known_limitations="SAIDI/SAIFI/CAIDI are RELATED_NOT_COMPARABLE to IESO system reliability. CAIDI is SAIDI/SAIFI when SAIFI ≠ 0, not an OEB published field. " + ZERO_CAVEAT),
    dict(product_code=35, product_id="energy.ontario.distributor_service_quality_intelligence", name="Ontario Distributor Service Quality Intelligence",
         description="Verified OEB RRR 2.1.4.1 service-quality percentages.",
         published_metrics="lv_connections_pct,hv_connections_pct,telephone_accessibility_pct,appointments_met_pct,written_response_pct,reconnection_pct",
         derived_metrics="yoy_change",
         grain="distributor × reporting year × measure",
         customer_problem="Need governed distributor service-quality percentages without a composite score.",
         known_limitations="No weighted service-quality score is published. Peer percentiles live in the benchmark product."),
    dict(product_code=36, product_id="energy.ontario.distributor_interruption_cause_intelligence", name="Ontario Distributor Interruption Cause Intelligence",
         description="OEB RRR 2.1.4.2 interruption cause composition by distributor and year.",
         published_metrics="interruption_count,cause_of_interruption",
         derived_metrics="cause_share_pct,yoy_saidi_change",
         grain="distributor × reporting year × cause of interruption",
         customer_problem="Need interruption-cause composition as OEB publishes it, without inferred root-cause claims.",
         known_limitations="Cause share uses interruption counts for the same distributor, year, and republication. No causal claims beyond OEB categories. " + ZERO_CAVEAT),
    dict(product_code=37, product_id="energy.ontario.distributor_performance_benchmark_data", name="Ontario Distributor Performance Benchmark Data",
         description="Aligned distributor measures with peer median, percentile, and rank. Not a weighted index.",
         published_metrics=None,
         derived_metrics="peer_median,peer_percentile,rank_highest,yoy_change,benchmark_n",
         grain="reporting year × metric × distributor",
         customer_problem="Need peer context for distributor measures without a composite utility score.",
         known_limitations="Population is ALL ELIGIBLE ONTARIO ELECTRICITY DISTRIBUTORS with a non-null value for that year and metric. Missing values are excluded transparently via excluded_count. No weighted score."),
]

OEB_METRICS = [
    dict(slug="total_customers_or_connections", display_name="Total Customers or Connections", classification=PUBLISHED,
         methodology_owner="OEB", ieso_published=False, unit="count", unit_symbol="n", measure_type="count",
         time_grain="annual", business_definition="RRR 2.1.2 Total_Customers_or_Connections. Grain is customers OR connections.",
         technical_definition="Total_Customers_or_Connections", certification_status="validated"),
    dict(slug="metered_consumption_kwh", display_name="Metered Consumption kWh", classification=PUBLISHED,
         methodology_owner="OEB", unit="kilowatt_hour", unit_symbol="kWh", measure_type="energy", time_grain="annual",
         business_definition="RRR 2.1.5.4 Metered_Consumption_in_kWh_. Not IESO FSA hourly kWh.",
         technical_definition="Metered_Consumption_in_kWh_", certification_status="validated"),
    dict(slug="billing_demand_kw", display_name="Distributor Demand kW", classification=PUBLISHED,
         methodology_owner="OEB", unit="kilowatt", unit_symbol="kW", measure_type="power", time_grain="annual",
         business_definition="RRR 2.1.5.4 Demand_in_kW. Not IESO Ontario Demand MW.",
         technical_definition="Demand_in_kW", certification_status="validated"),
    dict(slug="consumption_mwh", display_name="Metered Consumption MWh", classification=DERIVED,
         formula="metered_consumption_kwh / 1000", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="megawatt_hour", unit_symbol="MWh", measure_type="energy", time_grain="annual",
         business_definition="Unit conversion of published kWh.", certification_status="validated"),
    dict(slug="customer_growth_pct", display_name="Customer Growth Percent", classification=DERIVED,
         formula="(current - prior) / prior * 100", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="annual",
         zero_denominator_rule="prior = 0 -> NULL", certification_status="validated"),
    dict(slug="saidi_total", display_name="SAIDI Total", classification=PUBLISHED, methodology_owner="OEB",
         unit="hours_per_customer", unit_symbol="h", measure_type="reliability", time_grain="annual",
         business_definition="RRR 2.1.4.2 Total_SAIDI.", technical_definition="Total_SAIDI", certification_status="validated"),
    dict(slug="saifi_total", display_name="SAIFI Total", classification=PUBLISHED, methodology_owner="OEB",
         unit="interruptions_per_customer", unit_symbol="n", measure_type="reliability", time_grain="annual",
         business_definition="RRR 2.1.4.2 Total_SAIFI.", technical_definition="Total_SAIFI", certification_status="validated"),
    dict(slug="caidi", display_name="CAIDI", classification=DERIVED, formula="saidi_total / saifi_total",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", unit="hours_per_interruption", unit_symbol="h",
         measure_type="reliability", time_grain="annual", zero_denominator_rule="saifi_total = 0 -> NULL",
         business_definition="Ask Bhalo derived. Not published as CAIDI by OEB in Wave 1 XML.", certification_status="validated"),
    dict(slug="peer_median", display_name="Peer Median", classification=DERIVED, formula="median(eligible population)",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", unit="varies", unit_symbol="", measure_type="statistic",
         time_grain="annual", certification_status="validated"),
    dict(slug="peer_percentile", display_name="Peer Percentile", classification=DERIVED,
         formula="count(peers with value < this) / benchmark_n * 100", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", unit="percent", unit_symbol="%", measure_type="statistic", time_grain="annual",
         certification_status="validated"),
    dict(slug="connection_growth_pct", display_name="Connection Growth Percent", classification=DERIVED,
         formula="(current - prior) / prior * 100", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="annual",
         zero_denominator_rule="prior = 0 -> NULL", certification_status="validated"),
    dict(slug="rate_class_mix_pct", display_name="Rate Class Mix Percent", classification=DERIVED,
         formula="class_count / distributor_total * 100", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="annual",
         zero_denominator_rule="total = 0 -> NULL", certification_status="validated"),
    dict(slug="yoy_consumption_growth_pct", display_name="Year-over-Year Consumption Growth Percent", classification=DERIVED,
         formula="(current - prior) / prior * 100", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="annual",
         zero_denominator_rule="prior = 0 -> NULL", certification_status="validated"),
    dict(slug="yoy_demand_growth_pct", display_name="Year-over-Year Demand Growth Percent", classification=DERIVED,
         formula="(current - prior) / prior * 100", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="annual",
         zero_denominator_rule="prior = 0 -> NULL", certification_status="validated"),
    dict(slug="rate_class_consumption_mix_pct", display_name="Rate Class Consumption Mix Percent", classification=DERIVED,
         formula="class_kwh / distributor_kwh * 100", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="annual",
         zero_denominator_rule="total = 0 -> NULL", certification_status="validated"),
    dict(slug="interruption_count", display_name="Interruption Count", classification=PUBLISHED, methodology_owner="OEB",
         unit="count", unit_symbol="n", measure_type="reliability", time_grain="annual",
         business_definition="RRR 2.1.4.2 Total_Number_of_Interruptions.",
         technical_definition="Total_Number_of_Interruptions", certification_status="validated"),
    dict(slug="yoy_saidi_change", display_name="Year-over-Year SAIDI Change", classification=DERIVED,
         formula="current_saidi - prior_saidi", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="hours_per_customer", unit_symbol="h", measure_type="reliability", time_grain="annual",
         certification_status="validated"),
    dict(slug="yoy_saifi_change", display_name="Year-over-Year SAIFI Change", classification=DERIVED,
         formula="current_saifi - prior_saifi", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="interruptions_per_customer", unit_symbol="n", measure_type="reliability", time_grain="annual",
         certification_status="validated"),
    dict(slug="yoy_caidi_change", display_name="Year-over-Year CAIDI Change", classification=DERIVED,
         formula="current_caidi - prior_caidi", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="hours_per_interruption", unit_symbol="h", measure_type="reliability", time_grain="annual",
         certification_status="validated"),
    dict(slug="cause_share_pct", display_name="Cause Share Percent", classification=DERIVED,
         formula="cause_interruptions / valid_total_interruptions * 100", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", unit="percent", unit_symbol="%", measure_type="ratio", time_grain="annual",
         zero_denominator_rule="total = 0 -> NULL", certification_status="validated"),
    dict(slug="rank_highest", display_name="Peer Rank", classification=DERIVED,
         formula="1 + count(peers with value > this)", formula_version="1.0.0", methodology_owner="Ask Bhalo",
         unit="rank", unit_symbol="", measure_type="statistic", time_grain="annual", certification_status="validated"),
    dict(slug="lv_connections_pct", display_name="Low Voltage Connections Percent", classification=PUBLISHED,
         methodology_owner="OEB", unit="percent", unit_symbol="%", measure_type="service_quality", time_grain="annual",
         business_definition="RRR 2.1.4.1 Low_Voltage_Connections_-_Percentage.",
         technical_definition="Low_Voltage_Connections_-_Percentage", certification_status="validated"),
]


def seed_increment_05(session: Session) -> None:
    _seed_family(session)
    _seed_canonical(session)
    for spec in OEB_METRICS:
        validate_metric_spec(spec)
        _upsert_metric(session, spec)
    _seed_formulas(session)
    _seed_mappings(session)
    _seed_products(session)
    _seed_graph(session)
    session.flush()


def _seed_family(session: Session) -> None:
    domain = session.scalar(select(ProductDomain).where(ProductDomain.slug == "energy-utilities"))
    if domain is None:
        domain = ProductDomain(slug="energy-utilities", name="Energy & Utilities", description="Canadian energy and utilities data products.")
        session.add(domain)
        session.flush()
    family = session.scalar(select(ProductFamily).where(ProductFamily.slug.in_({FAMILY, "ontario-utility-intelligence"})))
    if family is None:
        family = ProductFamily(
            slug=FAMILY,
            name=CATALOGUE_FAMILY,
            description="Governed OEB RRR distributor intelligence products.",
            domain_id=domain.id,
        )
        session.add(family)
        session.flush()
    else:
        family.name = CATALOGUE_FAMILY
    for spec in OEB_PRODUCTS:
        existing = session.scalar(
            select(ProductFamilyMember).where(
                ProductFamilyMember.family_id == family.id,
                ProductFamilyMember.planned_slug == spec["product_id"],
            )
        )
        if existing is None:
            session.add(
                ProductFamilyMember(
                    family_id=family.id,
                    planned_slug=spec["product_id"],
                    planned_name=spec["name"],
                    member_status="active",
                    description=spec["description"],
                )
            )
        else:
            existing.member_status = "active"
            existing.planned_name = spec["name"]


def _seed_canonical(session: Session) -> None:
    product = session.scalar(select(CanonicalProduct).where(CanonicalProduct.code == "O01"))
    payload = dict(
        slug="oeb_distributor_intelligence",
        name="OEB Distributor Intelligence",
        purpose="Internal governed OEB RRR distributor assets. Not a commercial API.",
        grain="distributor × reporting year (and rate class / cause where native)",
        native_grains="ANNUAL",
        business_key_notes="organization_id + reporting_year + native dimensions + source_report_version_id",
        vintage_strategy="Preserve every RRR republication. Current view uses latest republication_sequence.",
        population_scope="Ontario electricity distributors reporting RRR",
        commercial_exposed=False,
        contract_path="docs/product-discovery/ontario-electricity-distributor-intelligence.md",
        status="DATA_BUILDING",
    )
    if product is None:
        product = CanonicalProduct(code="O01", **payload)
        session.add(product)
        session.flush()
    else:
        for key, value in payload.items():
            setattr(product, key, value)
    assets = [
        ("oeb_distributor_customer_connection_annual", "std_oeb_rrr_observation", "distributor × year × rate class"),
        ("oeb_distributor_demand_consumption_annual", "std_oeb_rrr_observation", "distributor × year × rate class"),
        ("oeb_distributor_reliability_annual", "std_oeb_rrr_observation", "distributor × year × cause"),
        ("oeb_distributor_service_quality_annual", "std_oeb_rrr_observation", "distributor × year"),
        ("oeb_distributor_interruption_cause_annual", "std_oeb_rrr_observation", "distributor × year × cause"),
    ]
    for slug, table, grain in assets:
        row = session.scalar(select(CanonicalPhysicalAsset).where(CanonicalPhysicalAsset.slug == slug))
        if row is None:
            session.add(
                CanonicalPhysicalAsset(
                    canonical_product_id=product.id,
                    slug=slug,
                    name=slug.replace("_", " "),
                    physical_table=table,
                    grain=grain,
                    native_grain="ANNUAL",
                    business_key="organization + year + native dimensions + version",
                    vintage_in_business_key=True,
                    lifecycle="ACTIVE",
                )
            )
        else:
            row.physical_table = table
            row.lifecycle = "ACTIVE"


def _seed_formulas(session: Session) -> None:
    formulas = [
        dict(metric_slug="consumption_mwh", classification=DERIVED, formula="metered_consumption_kwh / 1000",
             formula_version="1.0.0", input_metrics="metered_consumption_kwh", unit="MWh", grain="ANNUAL"),
        dict(metric_slug="customer_growth_pct", classification=DERIVED, formula="(current - prior) / prior * 100",
             formula_version="1.0.0", input_metrics="total_customers_or_connections", unit="percent", grain="ANNUAL"),
        dict(metric_slug="caidi", classification=DERIVED, formula="saidi_total / saifi_total",
             formula_version="1.0.0", input_metrics="saidi_total,saifi_total", unit="hours", grain="ANNUAL"),
        dict(metric_slug="peer_percentile", classification=DERIVED,
             formula="count(peers with value < this) / benchmark_n * 100",
             formula_version="1.0.0", input_metrics="organization_value,benchmark_n", unit="percent", grain="ANNUAL"),
    ]
    for spec in formulas:
        row = session.scalar(
            select(MetricFormula).where(
                MetricFormula.metric_slug == spec["metric_slug"],
                MetricFormula.formula_version == spec["formula_version"],
            )
        )
        if row is None:
            session.add(MetricFormula(methodology_owner="Ask Bhalo", **spec))
        else:
            for key, value in spec.items():
                setattr(row, key, value)


def _seed_mappings(session: Session) -> None:
    for identity, fields in FIELD_MAPS.items():
        for source_field, (canonical, _unit, _measure) in fields.items():
            existing = session.scalar(
                select(SourceFieldMapping).where(
                    SourceFieldMapping.canonical_product == "oeb_distributor_intelligence",
                    SourceFieldMapping.canonical_field == canonical,
                    SourceFieldMapping.source_dataset_identity == identity,
                )
            )
            payload = dict(
                publisher="oeb",
                source_dataset_identity=identity,
                source_field_name=source_field,
                source_field_path=source_field,
                canonical_product="oeb_distributor_intelligence",
                canonical_field=canonical,
                verification_status="VERIFIED",
                verified_from="Live OEB RRR Access XML 2024-2 on 2026-08-27",
                notes="Element names read from dataroot records. Not inferred from snake_case.",
            )
            if existing is None:
                session.add(SourceFieldMapping(**payload))
            else:
                for key, value in payload.items():
                    setattr(existing, key, value)


def _seed_products(session: Session) -> None:
    for spec in OEB_PRODUCTS:
        row = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == spec["product_id"]))
        payload = dict(
            product_code=spec["product_code"],
            product_id=spec["product_id"],
            name=spec["name"],
            description=spec["description"],
            product_family=FAMILY,
            status="DATA_CONTRACTED",
            source_families="OEB RRR",
            canonical_products="oeb_distributor_intelligence",
            published_metrics=spec.get("published_metrics"),
            ieso_equations=None,
            derived_metrics=spec.get("derived_metrics"),
            commercial_reproducibility="PUBLICLY_REPRODUCIBLE_WITH_TRANSFORMATION",
            settlement_reproducibility="NOT_PUBLICLY_REPRODUCIBLE",
            grain=spec["grain"],
            history="RRR annual vintages once ingested",
            freshness="Annual OEB publication cadence",
            methodology_version="1.0.0",
            quality_status="unvalidated",
            known_limitations=spec["known_limitations"],
            prohibited_claims="Must not equate OEB distributor demand with IESO Ontario Demand. Must not publish a weighted utility score. Must not claim blank-to-zero origin.",
            commercial_priority=5,
            commercial_exposed=True,
            claim_types="DESCRIPTIVE,COMPARATIVE",
            missing_sources="OEB RRR Wave 1 ingest",
            existing_coverage=None,
            lifecycle="DATA_CONTRACTED",
            delivery_status="IN_BUILD",
            commercial_visible=True,
            data_available=False,
            api_available=False,
            download_available=False,
            catalogue_family=CATALOGUE_FAMILY,
            customer_problem=spec["customer_problem"],
            intended_users="Distributor analysts, regulators, and researchers using public RRR.",
        )
        if row is None:
            session.add(ConsumerProduct(**payload))
        elif row.lifecycle not in {"BETA", "LIVE"}:
            for key, value in payload.items():
                setattr(row, key, value)


def _seed_graph(session: Session) -> None:
    edges = [
        ("canonical_product", "O01", "DATASET_SUPPORTS_PRODUCT", "consumer_product", "energy.ontario.electricity_distributor_profile"),
        ("source_dataset", IDENTITY_212, "DATASET_SUPPORTS_PRODUCT", "consumer_product", "energy.ontario.distributor_customer_connection_intelligence"),
        ("source_dataset", IDENTITY_2154, "DATASET_SUPPORTS_PRODUCT", "consumer_product", "energy.ontario.distributor_demand_consumption_intelligence"),
        ("source_dataset", IDENTITY_2142, "DATASET_SUPPORTS_PRODUCT", "consumer_product", "energy.ontario.distributor_reliability_intelligence"),
        ("source_dataset", IDENTITY_2141, "DATASET_SUPPORTS_PRODUCT", "consumer_product", "energy.ontario.distributor_service_quality_intelligence"),
        ("source_dataset", IDENTITY_2142, "DATASET_SUPPORTS_PRODUCT", "consumer_product", "energy.ontario.distributor_interruption_cause_intelligence"),
        ("metric", "billing_demand_kw", "METRIC_RELATED_TO", "metric", "ontario_electricity_demand"),
        ("metric", "metered_consumption_kwh", "METRIC_RELATED_TO", "metric", "fsa_electricity_consumption"),
        ("metric", "saidi_total", "METRIC_RELATED_TO", "metric", "oeb_saidi"),
        ("publisher", "oeb", "OEB_PUBLISHES_DATASET", "source_dataset", IDENTITY_212),
        ("canonical_product", "O01", "PRODUCT_USES_METRIC", "metric", "saidi_total"),
        ("canonical_product", "O01", "PRODUCT_USES_METRIC", "metric", "metered_consumption_kwh"),
    ]
    for src_type, src_id, rel, tgt_type, tgt_id in edges:
        existing = session.scalar(
            select(SemanticEdge).where(
                SemanticEdge.source_entity_type == src_type,
                SemanticEdge.source_entity_id == src_id,
                SemanticEdge.relationship_type == rel,
                SemanticEdge.target_entity_type == tgt_type,
                SemanticEdge.target_entity_id == tgt_id,
            )
        )
        if existing is None:
            session.add(
                SemanticEdge(
                    source_entity_type=src_type,
                    source_entity_id=src_id,
                    relationship_type=rel,
                    target_entity_type=tgt_type,
                    target_entity_id=tgt_id,
                    confidence="high",
                    relationship_status="active",
                    provenance="increment_05",
                )
            )
