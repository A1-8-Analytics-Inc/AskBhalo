"""Increment 04 semantic overlay: OEB glossary, metrics, comparability, graph, opportunities."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.ingestion.sources.oeb.profile import profile_priority_oeb_sources
from data_platform.master_data.seed import seed_utility_master
from data_platform.metadata.semantic_seed import _edge, _term, _upsert_term
from data_platform.models.catalog import DataProduct, Metric, ProductDomain, ProductFamily, ProductFamilyMember
from data_platform.models.lineage import Transformation
from data_platform.models.organization import MetricCrossComparability, Organization, ProductOpportunity
from data_platform.models.semantic import GlossaryTerm, TermRelation
from data_platform.models.source import Publisher, SourceDataset

OWNER = "Ask Bhalo Data Products"
STEWARD = "Ask Bhalo Data Governance"

OEB_TERMS = [
    _term("electricity_distributor", "Electricity Distributor", "Electricity Distributor",
          "A licensed local electricity distribution company that delivers electricity to end customers in a service territory.",
          "OEB licences and RRR reporting use electricity distributor / LDC.",
          "Ask Bhalo canonical organization type electricity_distributor. Not IESO and not a generator.",
          "utility", "OEB"),
    _term("local_distribution_company", "Local Distribution Company", "Electricity Distributor",
          "Common industry name for an Ontario electricity distributor.",
          "Used interchangeably with LDC in Ontario regulatory practice.",
          "Preferred Ask Bhalo term is Electricity Distributor. LDC is an abbreviation.",
          "utility", "OEB"),
    _term("ldc", "LDC", "Electricity Distributor",
          "Abbreviation of Local Distribution Company.",
          "Ontario regulatory shorthand.",
          "Maps to Electricity Distributor. Not an IESO market participant class by itself.",
          "utility", "OEB"),
    _term("customer", "Customer", "Customer",
          "An electricity account or billed customer reported by a distributor under RRR, distinct from a connection.",
          "OEB RRR 2.1.2 splits customers versus connections.",
          "Distributor-reported customer count. Not an IESO market customer.",
          "customers", "OEB"),
    _term("connection", "Connection", "Connection",
          "A physical service connection reported by a distributor, which may not equal a billed customer.",
          "OEB RRR 2.1.2 Customer_or_Connections dimension.",
          "Do not treat connection counts as customer counts without the source discriminator.",
          "customers", "OEB"),
    _term("rate_class", "Rate Class", "Rate Class",
          "A tariff grouping used to bill distribution customers.",
          "OEB publishes generic rate classes in RRR; detailed utility classes are omitted for confidentiality.",
          "Ask Bhalo RateClass reference stores generic classes only unless a source publishes more.",
          "rates", "OEB"),
    _term("generic_rate_class", "Generic Rate Class", "Generic Rate Class",
          "OEB's confidentiality-safe grouping of rate classes such as Residential and GS < 50 kW.",
          "RRR 2.1.2 Rate_Class and 2.1.5.4 Rate_Class_-_Generic.",
          "Not a utility-specific tariff. Absence of detail is source metadata, not missingness in Ask Bhalo.",
          "rates", "OEB"),
    _term("consumption", "Consumption", "Electricity Consumption",
          "Energy used by distribution customers, typically metered kWh in OEB RRR.",
          "OEB RRR 2.1.5.4 Metered_Consumption_in_kWh_.",
          "Related to IESO electricity consumption but distributor annual kWh is not FSA hourly kWh and not system MW.",
          "consumption", "OEB"),
    _term("billing_demand", "Billing Demand", "Billing Demand",
          "Demand determinant used for distribution billing, reported in kW.",
          "OEB RRR 2.1.5.4 Demand_in_kW.",
          "Not Ontario Demand MW. Related as a demand concept only.",
          "demand", "OEB"),
    _term("distribution_demand", "Distribution Demand", "Billing Demand",
          "Demand as seen in the distribution billing context.",
          "OEB Demand and Revenue RRR.",
          "Distributor + rate-class annual determinant. Not IESO system demand.",
          "demand", "OEB"),
    _term("peak_load", "Peak Load", "Distributor Peak Load",
          "Maximum distributor load over a stated season or average, with or without embedded generation.",
          "OEB RRR 2.1.5.5 winter/summer/average peak load fields.",
          "Related to peak demand. Not IESO transmission tariff peak and not hourly Ontario Demand max.",
          "demand", "OEB"),
    _term("summer_peak", "Summer Peak", "Summer Peak Load",
          "Distributor summer peak load (kW), with or without embedded generation.",
          "OEB RRR 2.1.5.5 Summer_Peak_Load_* fields.",
          "Seasonal distributor peak. Not IESO summer system peak unless separately defined.",
          "demand", "OEB"),
    _term("winter_peak", "Winter Peak", "Winter Peak Load",
          "Distributor winter peak load (kW), with or without embedded generation.",
          "OEB RRR 2.1.5.5 Winter_Peak_Load_* fields.",
          "Seasonal distributor peak.",
          "demand", "OEB"),
    _term("average_peak_load", "Average Peak Load", "Average Peak Load",
          "Distributor average peak load with or without embedded generation.",
          "OEB RRR 2.1.5.5 Average_Peak_Load_* fields.",
          "OEB utility characteristic, not IESO average hourly demand.",
          "demand", "OEB"),
    _term("load_factor", "Load Factor", "Load Factor",
          "Ratio of average load to peak load. OEB publishes distributor load factor with/without embedded generation.",
          "OEB RRR 2.1.5.5 Average_Load_Factor_*_Percentage.",
          "Related to Ask Bhalo monthly load factor from IESO hourly demand, but not the same formula, grain, or entity.",
          "demand", "OEB"),
    _term("embedded_generation", "Embedded Generation", "Embedded Generation",
          "Generation connected within a distribution system rather than the IESO-controlled grid.",
          "OEB utility characteristics distinguish peaks with and without embedded generation.",
          "Changes distributor peak/load-factor interpretation. Not IESO embedded generation schedules.",
          "supply", "OEB"),
    _term("service_area", "Service Area", "Service Territory",
          "The geography a distributor is licensed or mapped to serve.",
          "OEB GIS service-area mapping data and RRR licensed km².",
          "Current GIS is not a historical territory reconstruction.",
          "geography", "OEB"),
    _term("licensed_service_area", "Licensed Service Area", "Licensed Service Area",
          "Rural, urban, and total licensed area in square kilometres from RRR 2.1.5.5.",
          "OEB Utility Characteristics.",
          "Area (km²), not a GIS polygon. Complement to Service Territory geometry.",
          "geography", "OEB"),
    _term("circuit_kilometre", "Circuit Kilometre", "Circuit Kilometre",
          "Length of distribution circuit, overhead or underground, primary or secondary.",
          "OEB RRR 2.1.5.5 circuit kilometre fields. Primary/secondary split after 2019.",
          "Infrastructure measure, not demand.",
          "infrastructure", "OEB"),
    _term("primary_line", "Primary Line", "Primary Line",
          "Primary distribution circuit kilometres.",
          "OEB RRR 2.1.5.5 after 2019.",
          "Subset of circuit kilometres.",
          "infrastructure", "OEB"),
    _term("secondary_line", "Secondary Line", "Secondary Line",
          "Secondary distribution circuit kilometres.",
          "OEB RRR 2.1.5.5 after 2019.",
          "Subset of circuit kilometres.",
          "infrastructure", "OEB"),
    _term("overhead_circuit", "Overhead Circuit", "Overhead Circuit",
          "Overhead circuit kilometres of line.",
          "OEB RRR 2.1.5.5.",
          "Infrastructure attribute.",
          "infrastructure", "OEB"),
    _term("underground_circuit", "Underground Circuit", "Underground Circuit",
          "Underground circuit kilometres of line.",
          "OEB RRR 2.1.5.5.",
          "Infrastructure attribute.",
          "infrastructure", "OEB"),
    _term("service_quality", "Service Quality", "Service Quality",
          "Distributor performance against Distribution System Code service quality requirements.",
          "OEB RRR 2.1.4.1.",
          "Not system reliability (SAIDI/SAIFI) and not IESO operational quality.",
          "reliability", "OEB"),
    _term("system_reliability", "System Reliability", "System Reliability",
          "Distributor interruption performance, typically SAIDI/SAIFI with major-event splits.",
          "OEB RRR 2.1.4.2.",
          "Distributor reliability, not IESO system adequacy.",
          "reliability", "OEB"),
    _term("major_event", "Major Event", "Major Event",
          "An interruption event meeting OEB major-event criteria, reported separately from day-to-day reliability.",
          "OEB RRR 2.1.4.2 and 2.1.4.2.10.",
          "Major-event SAIDI/SAIFI must not be silently mixed with excluding-major-event variants.",
          "reliability", "OEB"),
    _term("saidi", "SAIDI", "SAIDI",
          "System Average Interruption Duration Index — customer-hours of interruption per customer.",
          "OEB RRR 2.1.4.2 Total_SAIDI and major/non-major variants.",
          "Distributor reliability metric. Zeros may be publisher-imputed.",
          "reliability", "OEB"),
    _term("saifi", "SAIFI", "SAIFI",
          "System Average Interruption Frequency Index — interruptions per customer.",
          "OEB RRR 2.1.4.2 Total_SAIFI and variants.",
          "Distributor reliability metric.",
          "reliability", "OEB"),
    _term("caidi", "CAIDI", "CAIDI",
          "Customer Average Interruption Duration Index, typically SAIDI/SAIFI when both are defined.",
          "Not always published as a native OEB Open Data field.",
          "Ask Bhalo does not derive CAIDI in Increment 04.",
          "reliability", "OEB"),
    _term("capital_expenditure", "Capital Expenditure", "Capital Expenditure",
          "Distributor capital spending reported under RRR 2.1.5.2.",
          "OEB Capital RRR.",
          "Not ingested in Increment 04. Distinct from IESO capacity.",
          "finance", "OEB"),
    _term("contributed_capital", "Contributed Capital", "Contributed Capital",
          "Capital contributions reported in OEB capital RRR.",
          "OEB RRR 2.1.5.2.",
          "Financial, not a demand metric.",
          "finance", "OEB"),
    _term("gross_addition", "Gross Addition", "Gross Addition",
          "Gross capital additions in OEB capital RRR.",
          "OEB RRR 2.1.5.2.",
          "Financial.",
          "finance", "OEB"),
    _term("write_off", "Write-Off", "Write-Off",
          "Capital write-offs in OEB capital RRR.",
          "OEB RRR 2.1.5.2.",
          "Financial.",
          "finance", "OEB"),
    _term("distribution_revenue", "Distribution Revenue", "Distribution Revenue",
          "Revenue associated with distribution service. Related to annual billings in 2.1.5.4.",
          "OEB Demand and Revenue / financial RRR.",
          "Not IESO market settlement revenue.",
          "finance", "OEB"),
    _term("billings", "Billings", "Annual Billings",
          "Annual billings (USoA 4080) by generic rate class.",
          "OEB RRR 2.1.5.4 Annual_Billings_-_USoA_4080_-_Dollars.",
          "Distributor financial determinant.",
          "finance", "OEB"),
    _term("regulated_return_on_equity", "Regulated Return on Equity", "Regulated ROE",
          "Distributor ROE calculated on the same basis as used to establish base rates.",
          "OEB RRR 2.1.5.6.",
          "Not a market return. Not ingested in Increment 04.",
          "finance", "OEB"),
    _term("roe", "ROE", "Regulated ROE",
          "Abbreviation of regulated return on equity in the OEB context.",
          "OEB RRR 2.1.5.6.",
          "Do not confuse with unregulated or market ROE.",
          "finance", "OEB"),
    _term("rate_base", "Rate Base", "Rate Base",
          "The capital base on which regulated return is earned.",
          "Referenced in OEB rate-setting; not assumed present as an Open Data field in Increment 04.",
          "Related to ROE. Not populated unless a source field exists.",
          "finance", "OEB"),
    _term("distribution_rate", "Distribution Rate", "Distribution Rate",
          "The approved charge for distribution service, by rate class.",
          "OEB current and historical distribution rates datasets.",
          "Catalogued. Not a commercial rates product in Increment 04.",
          "rates", "OEB"),
    _term("leap", "LEAP", "LEAP",
          "Low-Income Energy Assistance Program emergency financial assistance.",
          "OEB RRR 2.1.16. Blanks populated with zeros.",
          "Social-assistance program metric, not demand.",
          "customers", "OEB"),
    _term("ontario_electricity_system", "Ontario Electricity System", "Ontario Electricity System",
          "The IESO-operated bulk electricity system and wholesale market.",
          "IESO mandate language.",
          "Distributors participate in this system but OEB distributor metrics are not system metrics.",
          "system", "Ask Bhalo"),
    _term("distributor_demand", "Distributor Demand", "Distributor Demand",
          "Umbrella for OEB billing demand and distributor peak load measures.",
          "Ask Bhalo grouping of OEB demand kW fields.",
          "Related to Electricity Demand. Not exactly Ontario Demand.",
          "demand", "Ask Bhalo"),
]


def seed_increment_04(session: Session) -> None:
    _seed_oeb_transformations(session)
    terms = _seed_oeb_glossary(session)
    _seed_cross_publisher_relations(session, terms)
    _annotate_ieso_signatures(session)
    _seed_oeb_metrics(session, terms)
    _seed_comparability(session)
    _seed_product_family(session)
    seed_utility_master(session)
    profile_priority_oeb_sources(session)
    _seed_graph(session)


def _seed_oeb_glossary(session: Session) -> dict[str, GlossaryTerm]:
    return {spec["slug"]: _upsert_term(session, spec) for spec in OEB_TERMS}


def _seed_cross_publisher_relations(session: Session, terms: dict[str, GlossaryTerm]) -> None:
    extra = [
        ("electricity_demand", "ontario_demand", "BROADER", "IESO Ontario Demand is a system-scope demand measure."),
        ("electricity_demand", "distributor_demand", "BROADER", "OEB distributor demand is a billing/distribution-scope measure."),
        ("electricity_consumption", "consumption", "RELATED", "Both are energy used; grains and reporting entities differ."),
        ("peak_demand", "peak_load", "RELATED", "Peak concepts at different entity and temporal grains."),
        ("electricity_distributor", "ontario_electricity_system", "RELATED", "Distributors participate in the Ontario electricity system."),
        ("ontario_demand", "distributor_demand", "NOT_EQUIVALENT", "System MW versus distributor billing kW."),
        ("market_demand", "billing_demand", "NOT_EQUIVALENT", "IESO market demand includes exports; OEB demand is billed kW."),
        ("load_factor", "load_factor", "RELATED", None),
        ("local_distribution_company", "electricity_distributor", "EXACT", "LDC is the common name for electricity distributor."),
        ("ldc", "electricity_distributor", "EXACT", None),
        ("saidi", "system_reliability", "NARROWER", None),
        ("saifi", "system_reliability", "NARROWER", None),
        ("licensed_service_area", "service_area", "NARROWER", None),
        ("billing_demand", "distributor_demand", "NARROWER", None),
        ("peak_load", "distributor_demand", "NARROWER", None),
        ("roe", "regulated_return_on_equity", "EXACT", None),
    ]
    # load_factor RELATED to itself is wrong - skip if same slug
    pairs = [p for p in extra if not (p[0] == p[1] and p[2] == "RELATED")]
    for from_slug, to_slug, rel, notes in pairs:
        source = session.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == from_slug))
        target = session.scalar(select(GlossaryTerm).where(GlossaryTerm.slug == to_slug))
        if source is None or target is None or source.id == target.id:
            continue
        exists = session.scalar(
            select(TermRelation).where(
                TermRelation.from_term_id == source.id,
                TermRelation.to_term_id == target.id,
                TermRelation.relation_type == rel,
            )
        )
        if exists is None:
            session.add(TermRelation(from_term_id=source.id, to_term_id=target.id, relation_type=rel, notes=notes))


def _annotate_ieso_signatures(session: Session) -> None:
    specs = {
        "ontario_electricity_demand": dict(
            entity_scope="Ontario power system",
            geographic_scope="Ontario",
            system_boundary="IESO system definition",
            publisher_slug="ieso",
            customer_scope=None,
            rate_class_scope=None,
            embedded_generation_context="included_in_ieso_ontario_demand",
            joinable_via_utility_master=False,
            suitable_for_utility_benchmarking=False,
        ),
        "market_demand": dict(
            entity_scope="IESO-administered market",
            geographic_scope="Ontario plus export schedules",
            system_boundary="IESO market definition",
            publisher_slug="ieso",
            joinable_via_utility_master=False,
        ),
        "monthly_load_factor": dict(
            entity_scope="Ontario power system",
            geographic_scope="Ontario",
            system_boundary="IESO hourly Ontario Demand aggregation",
            publisher_slug="ieso",
            joinable_via_utility_master=False,
        ),
        "fsa_electricity_consumption": dict(
            entity_scope="residential and small GS <50 kW smart-meter accounts",
            geographic_scope="FSA",
            publisher_slug="ieso",
            rate_class_scope="residential_and_gs_lt_50kw",
        ),
    }
    for slug, values in specs.items():
        row = session.scalar(select(Metric).where(Metric.slug == slug))
        if row is None:
            continue
        for key, value in values.items():
            setattr(row, key, value)


def _seed_oeb_metrics(session: Session, terms: dict[str, GlossaryTerm]) -> None:
    metrics = [
        {
            "slug": "oeb_distributor_consumption_kwh",
            "display_name": "OEB Distributor Consumption kWh",
            "unit": "kilowatt_hour",
            "unit_symbol": "kWh",
            "measure_type": "energy",
            "time_grain": "annual",
            "frequency": "annual",
            "geographic_grain": "distributor",
            "entity_scope": "electricity distributor + generic rate class",
            "geographic_scope": "licensed service territory",
            "customer_scope": "customers_or_connections",
            "rate_class_scope": "generic_rate_class",
            "system_boundary": "distribution customer billing context",
            "embedded_generation_context": "not_stated",
            "publisher_slug": "oeb",
            "publisher_imputed_zeros": True,
            "suitable_for_utility_benchmarking": True,
            "joinable_via_utility_master": True,
            "certification_status": "draft",
            "business_definition": "Annual metered consumption (kWh) reported by electricity distributors in RRR 2.1.5.4.",
            "technical_definition": "Source field Metered_Consumption_in_kWh_. Grain: distributor × year × generic rate class.",
            "known_limitations": "Zeros may be publisher-imputed. Not IESO demand MW. Not FSA hourly kWh.",
            "subdomain": "consumption",
        },
        {
            "slug": "oeb_distributor_demand_kw",
            "display_name": "OEB Distributor Demand kW",
            "unit": "kilowatt",
            "unit_symbol": "kW",
            "measure_type": "power",
            "time_grain": "annual",
            "frequency": "annual",
            "geographic_grain": "distributor",
            "entity_scope": "electricity distributor + generic rate class",
            "geographic_scope": "licensed service territory",
            "customer_scope": "customers_or_connections",
            "rate_class_scope": "generic_rate_class",
            "system_boundary": "distribution customer billing context",
            "publisher_slug": "oeb",
            "publisher_imputed_zeros": True,
            "suitable_for_utility_benchmarking": True,
            "joinable_via_utility_master": True,
            "certification_status": "draft",
            "business_definition": "Annual billing/distribution demand (kW) reported in RRR 2.1.5.4.",
            "technical_definition": "Source field Demand_in_kW. Not IESO Ontario Demand MW.",
            "known_limitations": "Related to electricity demand but not comparable without an uncertified transformation.",
            "subdomain": "demand",
        },
        {
            "slug": "oeb_distributor_customers",
            "display_name": "OEB Distributor Customers",
            "unit": "count",
            "unit_symbol": "count",
            "measure_type": "count",
            "time_grain": "annual",
            "frequency": "annual",
            "geographic_grain": "distributor",
            "entity_scope": "electricity distributor + generic rate class",
            "rate_class_scope": "generic_rate_class",
            "system_boundary": "RRR customers versus connections",
            "publisher_slug": "oeb",
            "joinable_via_utility_master": True,
            "suitable_for_utility_benchmarking": True,
            "certification_status": "draft",
            "business_definition": "Customer or connection counts by generic rate class from RRR 2.1.2.",
            "technical_definition": "Total_Customers_or_Connections with Customer_or_Connections discriminator.",
            "subdomain": "customers",
        },
        {
            "slug": "oeb_distributor_peak_load_kw",
            "display_name": "OEB Distributor Peak Load kW",
            "unit": "kilowatt",
            "unit_symbol": "kW",
            "measure_type": "power",
            "time_grain": "annual",
            "frequency": "annual",
            "geographic_grain": "distributor",
            "entity_scope": "electricity distributor",
            "system_boundary": "distributor peak with/without embedded generation",
            "embedded_generation_context": "with_and_without_variants",
            "publisher_slug": "oeb",
            "joinable_via_utility_master": True,
            "suitable_for_utility_benchmarking": True,
            "certification_status": "draft",
            "business_definition": "Seasonal and average peak load from RRR 2.1.5.5.",
            "technical_definition": "Separate fields for summer/winter/average and with/without embedded generation.",
            "subdomain": "demand",
        },
        {
            "slug": "oeb_saidi",
            "display_name": "OEB SAIDI",
            "unit": "hours_per_customer",
            "unit_symbol": "h/cust",
            "measure_type": "reliability",
            "time_grain": "annual",
            "frequency": "annual",
            "geographic_grain": "distributor",
            "entity_scope": "electricity distributor",
            "system_boundary": "distributor interruption duration, major-event variants",
            "publisher_slug": "oeb",
            "publisher_imputed_zeros": True,
            "joinable_via_utility_master": True,
            "suitable_for_utility_benchmarking": True,
            "certification_status": "draft",
            "business_definition": terms["saidi"].business_definition,
            "technical_definition": "Total_SAIDI and major/non-major variants. Zeros may be publisher-imputed.",
            "subdomain": "reliability",
        },
        {
            "slug": "oeb_saifi",
            "display_name": "OEB SAIFI",
            "unit": "interruptions_per_customer",
            "unit_symbol": "int/cust",
            "measure_type": "reliability",
            "time_grain": "annual",
            "frequency": "annual",
            "geographic_grain": "distributor",
            "entity_scope": "electricity distributor",
            "publisher_slug": "oeb",
            "publisher_imputed_zeros": True,
            "joinable_via_utility_master": True,
            "suitable_for_utility_benchmarking": True,
            "certification_status": "draft",
            "business_definition": terms["saifi"].business_definition,
            "technical_definition": "Total_SAIFI and major/non-major variants.",
            "subdomain": "reliability",
        },
    ]
    from data_platform.metadata.increment03_seed import _upsert_metric

    for spec in metrics:
        _upsert_metric(session, spec)


def _seed_comparability(session: Session) -> None:
    pairs = [
        (
            "ontario_electricity_demand",
            "oeb_distributor_demand_kw",
            "RELATED_NOT_COMPARABLE",
            "IESO Ontario Demand is hourly system MW. OEB distributor demand is annual billed kW by rate class. Related demand concepts; not comparable and never EXACT.",
        ),
        (
            "market_demand",
            "oeb_distributor_demand_kw",
            "NOT_COMPARABLE",
            "IESO Market Demand includes export schedules. OEB Demand & Revenue is distribution billing demand.",
        ),
        (
            "fsa_electricity_consumption",
            "oeb_distributor_consumption_kwh",
            "RELATED_NOT_COMPARABLE",
            "Both are energy (kWh) but IESO is hourly FSA residential/small GS; OEB is annual distributor generic rate class. No certified transformation.",
        ),
        (
            "ontario_electricity_demand",
            "oeb_distributor_consumption_kwh",
            "NOT_COMPARABLE",
            "Power (MW) versus energy (kWh); system versus distributor; hourly versus annual.",
        ),
        (
            "daily_peak_demand",
            "oeb_distributor_peak_load_kw",
            "RELATED_NOT_COMPARABLE",
            "IESO daily peak is max hourly Ontario Demand MW. OEB peak load is a distributor seasonal/average kW characteristic.",
        ),
        (
            "monthly_load_factor",
            "oeb_distributor_peak_load_kw",
            "RELATED_NOT_COMPARABLE",
            "Load-factor concepts can be related; IESO monthly load factor is not OEB utility-characteristic load factor.",
        ),
    ]
    forbidden_exact = {
        ("ontario_electricity_demand", "oeb_distributor_demand_kw"),
        ("market_demand", "oeb_distributor_demand_kw"),
        ("ontario_electricity_demand", "oeb_distributor_consumption_kwh"),
    }
    for left_slug, right_slug, status, rationale in pairs:
        if (left_slug, right_slug) in forbidden_exact:
            assert status != "EXACTLY_COMPARABLE"
        left = session.scalar(select(Metric).where(Metric.slug == left_slug))
        right = session.scalar(select(Metric).where(Metric.slug == right_slug))
        if left is None or right is None:
            continue
        if status == "EXACTLY_COMPARABLE":
            raise RuntimeError(f"Refusing EXACT comparability between {left_slug} and {right_slug}")
        row = session.scalar(
            select(MetricCrossComparability).where(
                MetricCrossComparability.left_metric_id == left.id,
                MetricCrossComparability.right_metric_id == right.id,
            )
        )
        if row is None:
            session.add(
                MetricCrossComparability(
                    left_metric_id=left.id,
                    right_metric_id=right.id,
                    comparability_status=status,
                    rationale=rationale,
                    transformation_certified=False,
                    source_authority="Ask Bhalo Data Governance",
                )
            )
        else:
            if row.comparability_status == "EXACTLY_COMPARABLE":
                raise RuntimeError("Existing EXACT comparability between IESO and OEB demand is forbidden.")
            row.comparability_status = status
            row.rationale = rationale
            row.transformation_certified = False


def _seed_product_family(session: Session) -> None:
    domain = session.scalar(select(ProductDomain).where(ProductDomain.slug == "energy-utilities"))
    if domain is None:
        domain = ProductDomain(
            slug="energy-utilities",
            name="Energy & Utilities",
            description="Canadian energy and utilities data products.",
        )
        session.add(domain)
        session.flush()
    family = session.scalar(select(ProductFamily).where(ProductFamily.slug == "ontario-utility-intelligence"))
    if family is None:
        family = ProductFamily(
            slug="ontario-utility-intelligence",
            name="Ontario Utility Intelligence",
            description="Future family for OEB-governed distributor intelligence products. None are released in Increment 04.",
            domain_id=domain.id,
        )
        session.add(family)
        session.flush()
    members = [
        (
            "energy.ontario.electricity_distributor_intelligence",
            "Ontario Electricity Distributor Intelligence",
            "discovery",
            "Customers & Connections + Demand & Revenue + Utility Characteristics + Reliability + Service Quality.",
        ),
        (
            "energy.ontario.utility_reliability",
            "Ontario Utility Reliability",
            "concept",
            "RRR 2.1.4.2 / 2.1.4.1 reliability and service quality.",
        ),
        (
            "energy.ontario.utility_rates",
            "Ontario Utility Rates",
            "concept",
            "Current and historical distribution rates. Not productized.",
        ),
        (
            "energy.ontario.distribution_infrastructure",
            "Ontario Distribution Infrastructure",
            "concept",
            "Circuit kilometres and service-area characteristics.",
        ),
    ]
    for slug, name, status, description in members:
        row = session.scalar(
            select(ProductFamilyMember).where(
                ProductFamilyMember.family_id == family.id,
                ProductFamilyMember.planned_slug == slug,
            )
        )
        if row is None:
            session.add(
                ProductFamilyMember(
                    family_id=family.id,
                    planned_slug=slug,
                    planned_name=name,
                    member_status=status,
                    description=description,
                    notes="Opportunity label only. Not a commercial data product.",
                )
            )
    opp = session.scalar(
        select(ProductOpportunity).where(
            ProductOpportunity.planned_slug == "energy.ontario.electricity_distributor_intelligence"
        )
    )
    payload = dict(
        name="Ontario Electricity Distributor Intelligence",
        status="DISCOVERY",
        family_slug="ontario-utility-intelligence",
        source_cluster="Customers & Connections + Demand & Revenue + Utility Characteristics + Reliability + Service Quality",
        customer_jobs=(
            "compare Ontario electricity distributors; benchmark utility performance; "
            "analyze demand/customer intensity; study reliability; understand service territories; "
            "support utility consulting; support regulatory analysis; support infrastructure planning"
        ),
        notes="Increment 04 discovery record. Do not expose as a released product or commercial API.",
        commercial_exposed=False,
    )
    if opp is None:
        session.add(ProductOpportunity(planned_slug="energy.ontario.electricity_distributor_intelligence", **payload))
    else:
        for key, value in payload.items():
            setattr(opp, key, value)


def _seed_oeb_transformations(session: Session) -> None:
    specs = [
        {
            "id": "oeb_blank_to_zero",
            "name": "OEB publisher blank-to-zero",
            "description": "OEB populates distributor-left-blank RRR data points with zeros before publishing Open Data.",
            "version": "1.0.0",
            "code_reference": "data_platform.governance.zero_semantics:classify_published_zero",
            "origin": "SOURCE_PUBLISHER_TRANSFORMATION",
        },
        {
            "id": "oeb_catalog_normalize",
            "name": "OEB catalog metadata normalize",
            "description": "Parse inventory and detail pages into SourceDataset metadata without altering file payloads.",
            "version": "1.0.0",
            "code_reference": "data_platform.ingestion.sources.oeb.catalog_parser:parse_oeb_inventory",
            "origin": "ASK_BHALO_TRANSFORMATION",
        },
    ]
    for spec in specs:
        row = session.get(Transformation, spec["id"])
        if row is None:
            session.add(Transformation(**spec, active=True))
        else:
            for key, value in spec.items():
                if key != "id":
                    setattr(row, key, value)
    session.flush()


def _seed_graph(session: Session) -> None:
    oeb = session.scalar(select(Publisher).where(Publisher.slug == "oeb"))
    ieso = session.scalar(select(Publisher).where(Publisher.slug == "ieso"))
    if oeb is None:
        return
    for ds in session.scalars(select(SourceDataset).where(SourceDataset.publisher_id == oeb.id)).all():
        _edge(session, "Publisher", "oeb", "PUBLISHES", "SourceDataset", ds.slug, "increment_04")
        _edge(session, "Publisher", "oeb", "PUBLISHER_PUBLISHES_DATASET", "SourceDataset", ds.slug, "increment_04")
        if ds.regulated_entity_type == "electricity_distributor" or (ds.dataset_family == "rrr"):
            _edge(session, "SourceDataset", ds.slug, "REPORTED_BY", "OrganizationType", "electricity_distributor", "increment_04")
    demand_ds = session.scalar(
        select(SourceDataset).where(SourceDataset.identity_key.contains("2154-demand-and-revenue"))
    )
    if demand_ds:
        _edge(session, "SourceDataset", demand_ds.slug, "DATASET_SUPPORTS_METRIC", "Metric", "oeb_distributor_demand_kw", "increment_04")
        _edge(session, "SourceDataset", demand_ds.slug, "DATASET_SUPPORTS_METRIC", "Metric", "oeb_distributor_consumption_kwh", "increment_04")
        _edge(session, "Metric", "oeb_distributor_demand_kw", "RELATED_TO", "Metric", "ontario_electricity_demand", "increment_04")
        _edge(session, "Metric", "ontario_electricity_demand", "RELATED_TO", "Metric", "oeb_distributor_demand_kw", "increment_04")
        _edge(session, "Metric", "oeb_distributor_demand_kw", "HAS_TERM", "GlossaryTerm", "distributor_demand", "increment_04")
        _edge(session, "Metric", "oeb_distributor_consumption_kwh", "HAS_TERM", "GlossaryTerm", "consumption", "increment_04")
    cust = session.scalar(select(SourceDataset).where(SourceDataset.identity_key.contains("212-market-monitoring")))
    if cust:
        _edge(session, "SourceDataset", cust.slug, "DATASET_SUPPORTS_METRIC", "Metric", "oeb_distributor_customers", "increment_04")
    peak = session.scalar(select(SourceDataset).where(SourceDataset.identity_key.contains("2155-utility")))
    if peak:
        _edge(session, "SourceDataset", peak.slug, "DATASET_SUPPORTS_METRIC", "Metric", "oeb_distributor_peak_load_kw", "increment_04")
        _edge(session, "Metric", "oeb_distributor_peak_load_kw", "RELATED_TO", "Metric", "daily_peak_demand", "increment_04")
    rel = session.scalar(select(SourceDataset).where(SourceDataset.identity_key.contains("2142-system-reliability")))
    if rel:
        _edge(session, "SourceDataset", rel.slug, "DATASET_SUPPORTS_METRIC", "Metric", "oeb_saidi", "increment_04")
        _edge(session, "SourceDataset", rel.slug, "DATASET_SUPPORTS_METRIC", "Metric", "oeb_saifi", "increment_04")
    gis = session.scalar(select(SourceDataset).where(SourceDataset.identity_key.contains("service-areas-mapping")))
    if gis:
        _edge(session, "SourceDataset", gis.slug, "DESCRIBES", "ServiceTerritory", "ontario-electricity-distributor-service-areas", "increment_04")
        _edge(session, "ServiceTerritory", "ontario-electricity-distributor-service-areas", "OVERLAPS", "Geography", "bhalo:geo:ca:on", "increment_04")
    for org in session.scalars(select(Organization).where(Organization.organization_type == "electricity_distributor")).all():
        _edge(session, "Organization", org.canonical_id, "HAS_METRIC", "Metric", "oeb_distributor_demand_kw", "increment_04")
        _edge(session, "Organization", org.canonical_id, "HAS_METRIC", "Metric", "oeb_distributor_consumption_kwh", "increment_04")
        _edge(session, "Organization", org.canonical_id, "SERVES", "ServiceTerritory", "ontario-electricity-distributor-service-areas", "increment_04")
        if org.canonical_id.endswith("toronto-hydro-electric-system-limited"):
            _edge(session, "Organization", org.canonical_id, "HAS_ALIAS", "OrganizationAlias", "Toronto Hydro", "increment_04")
    _edge(session, "OrganizationType", "electricity_distributor", "PARTICIPANT_IN", "GlossaryTerm", "ontario_electricity_system", "increment_04")
    if ieso:
        _edge(session, "Publisher", "ieso", "RELATED_PUBLISHER", "Publisher", "oeb", "increment_04")
        _edge(session, "Publisher", "oeb", "RELATED_PUBLISHER", "Publisher", "ieso", "increment_04")
    _edge(session, "ProductOpportunity", "energy.ontario.electricity_distributor_intelligence", "OPPORTUNITY_STATUS", "Status", "DISCOVERY", "increment_04")
    released = session.scalar(select(DataProduct).where(DataProduct.slug == "energy.ontario.electricity_demand"))
    if released:
        _edge(session, "DataProduct", released.slug, "NOT_FED_BY", "Publisher", "oeb", "increment_04")
