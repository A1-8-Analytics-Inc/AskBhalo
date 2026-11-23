"""Increment 03.3 Track A metrics, formulas, and supporting-asset notes."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.governance.classifications import DERIVED, PUBLISHED, validate_metric_spec
from data_platform.metadata.increment03_seed import _upsert_metric
from data_platform.ingestion.sources.ieso.adequacy_parser import SOURCE_FIELD_NAMES
from data_platform.models.canonical import CanonicalPhysicalAsset, ConsumerProduct, MetricFormula, SourceFieldMapping
from data_platform.models.lineage import Transformation
from data_platform.models.source import Publisher, SourceDataset

TRACK_A_METRICS = [
    dict(slug="forecast_ontario_demand_mw", display_name="Forecast Ontario Demand",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly", native_grain="FORECAST_VINTAGE",
         business_definition="Adequacy Forecast Ontario Demand as published.",
         technical_definition="ForecastOntDemand/Demand/EnergyMW. Not replaced by Average or Peak Demand.",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="DESCRIPTIVE",
         population_scope="all Ontario demand", certification_status="validated"),
    dict(slug="forecast_average_demand_mw", display_name="Forecast Average Demand",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly", native_grain="FORECAST_VINTAGE",
         business_definition="Adequacy Average Demand as published.",
         technical_definition="AverageDemand/Demand/EnergyMW",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="forecast_peak_demand_mw", display_name="Forecast Peak Demand",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly", native_grain="FORECAST_VINTAGE",
         business_definition="Adequacy Peak Demand as published when inside the publisher horizon.",
         technical_definition="PeakDemand/Demand/EnergyMW. Blank after lead day 10 is EXPECTED_PARTIAL.",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="forecast_total_supply_mw", display_name="Forecast Total Supply",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         business_definition="Adequacy Total Supplies as published.",
         technical_definition="TotalSupplies/Supply/EnergyMW",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="forecast_total_requirement_mw", display_name="Forecast Total Requirement",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         business_definition="Adequacy Total Requirements as published.",
         technical_definition="TotalRequirements/Requirement/EnergyMW",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="forecast_capacity_excess_shortfall_mw", display_name="Forecast Capacity Excess/Shortfall",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         business_definition="Adequacy Excess Capacities as published. Customer measure remains the publisher value.",
         technical_definition="ExcessCapacities/Capacity/EnergyMW",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="forecast_energy_capacity_excess_shortfall_mwh", display_name="Forecast Energy Capacity Excess/Shortfall",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt_hour", unit_symbol="MWh", measure_type="energy", time_grain="hourly",
         business_definition="Adequacy Excess Energies as published.",
         technical_definition="ExcessEnergies/Energy/EnergyMWhr",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="average_forecast_error_mw", display_name="Average Demand Forecast Error",
         classification=DERIVED, formula="actual_average_demand_mw - forecast_average_demand_mw",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         business_definition="Realized average Ontario Demand minus Adequacy Average Demand.",
         zero_denominator_rule="n/a", null_rule="NULL until a complete actual exists",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="average_absolute_error_mw", display_name="Average Absolute Forecast Error",
         classification=DERIVED, formula="ABS(average_forecast_error_mw)", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="hourly", canonical_product_slug="demand_forecast_actual_hourly",
         claim_type="COMPARATIVE", certification_status="validated"),
    dict(slug="average_ape_pct", display_name="Average Absolute Percent Error",
         classification=DERIVED, formula="ABS(average_forecast_error_mw) / actual_average_demand_mw * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="hourly",
         zero_denominator_rule="actual_average_demand_mw = 0 -> NULL",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="peak_forecast_error_mw", display_name="Peak Demand Forecast Error",
         classification=DERIVED, formula="actual_peak_demand_mw - forecast_peak_demand_mw",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         null_rule="NULL outside publisher Peak horizon or without complete actual",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="fsa_consumption_mwh", display_name="FSA Consumption MWh",
         classification=DERIVED, formula="total_consumption_kwh / 1000", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt_hour", unit_symbol="MWh",
         measure_type="energy", time_grain="hourly", native_grain="HOURLY",
         business_definition="FSA kWh converted to MWh. Not Ontario Demand.",
         claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="total_consumption_kwh", display_name="FSA Total Consumption",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="kilowatt_hour", unit_symbol="kWh", measure_type="energy", time_grain="hourly",
         business_definition="Publisher TOTAL_CONSUMPTION. Blank/suppressed is not zero.",
         claim_type="DESCRIPTIVE", certification_status="validated"),
    dict(slug="premise_count", display_name="FSA Premise Count",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="count", unit_symbol="premises", measure_type="count", time_grain="hourly",
         business_definition="Publisher PREMISE_COUNT as published.",
         claim_type="DESCRIPTIVE", certification_status="validated"),
    dict(slug="forecast_improvement_mw", display_name="Forecast Improvement",
         classification=DERIVED,
         formula="ABS(first_available_forecast - actual) - ABS(last_pre_delivery_forecast - actual)",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="peak_absolute_error_mw", display_name="Peak Absolute Forecast Error",
         classification=DERIVED, formula="ABS(peak_forecast_error_mw)", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="hourly", canonical_product_slug="demand_forecast_actual_hourly",
         claim_type="COMPARATIVE", certification_status="validated"),
    dict(slug="peak_ape_pct", display_name="Peak Absolute Percent Error",
         classification=DERIVED, formula="ABS(peak_forecast_error_mw) / actual_peak_demand_mw * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="hourly",
         zero_denominator_rule="actual_peak_demand_mw = 0 -> NULL",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="average_demand_forecast_mae_mw", display_name="Average Demand Forecast MAE",
         classification=DERIVED, formula="AVG(average_absolute_error_mw)", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="period",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="share_of_reported_small_customer_load_pct", display_name="Share of Reported Small-Customer Load",
         classification=DERIVED, formula="group_consumption_kwh / total_reported_FSA_consumption_kwh * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="hourly",
         zero_denominator_rule="zero_or_null -> NULL",
         claim_type="DESCRIPTIVE", certification_status="validated"),
    dict(slug="fsa_peak_to_average_ratio", display_name="FSA Peak-to-Average Ratio",
         classification=DERIVED, formula="MAX(hourly_consumption_kwh) / AVG(hourly_consumption_kwh)",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="ratio", unit_symbol="ratio", measure_type="ratio", time_grain="as_grouped",
         zero_denominator_rule="zero_or_null -> NULL", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="industrial_sector_load_mwh", display_name="Industrial Sector Load",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt_hour", unit_symbol="MWh", measure_type="energy", time_grain="monthly",
         business_definition="Industrial Load by Sector as published. Not total directly connected load.",
         claim_type="DESCRIPTIVE", certification_status="validated"),
    dict(slug="directly_connected_load_mwh", display_name="Directly Connected Load",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt_hour", unit_symbol="MWh", measure_type="energy", time_grain="monthly",
         business_definition="Publisher Directly Connected Load. Must not be reconstructed from sector rows.",
         claim_type="DESCRIPTIVE", certification_status="validated"),
    dict(slug="sector_share_pct", display_name="Industrial Leaf-Sector Share",
         classification=DERIVED, formula="sector_mwh / SUM(leaf_sector_mwh) * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="monthly",
         zero_denominator_rule="zero_or_null -> NULL",
         comparability_requirement="LEAF_SECTOR only; publisher aggregates excluded",
         claim_type="DESCRIPTIVE", certification_status="validated"),
    dict(slug="sector_mom_growth_pct", display_name="Industrial Sector Month-over-Month Growth",
         classification=DERIVED, formula="(current_sector_mwh - previous_sector_mwh) / previous_sector_mwh * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="monthly",
         zero_denominator_rule="zero_or_null previous -> NULL", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="ontario_demand_mom_growth_pct", display_name="Ontario Demand Month-over-Month Growth",
         classification=DERIVED, formula="(current_demand_mwh - previous_demand_mwh) / previous_demand_mwh * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="monthly",
         zero_denominator_rule="zero_or_null previous -> NULL",
         null_rule="NULL unless both months are complete", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="relative_growth_differential_pct", display_name="Sector vs Ontario Demand Growth Differential",
         classification=DERIVED, formula="sector_mom_growth_pct - ontario_demand_mom_growth_pct",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="monthly",
         claim_type="COMPARATIVE", certification_status="validated"),
    dict(slug="realized_demand_deviation_mw", display_name="Realized Demand Deviation",
         classification=DERIVED, formula="actual_average_demand_mw - forecast_average_demand_mw",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         canonical_product_slug="demand_forecast_actual_hourly", claim_type="COMPARATIVE",
         certification_status="validated"),
]

TRACK_A_FORMULAS = [
    dict(metric_slug="average_forecast_error_mw", classification=DERIVED,
         formula="actual_average_demand_mw - forecast_average_demand_mw", formula_version="1.0.0",
         input_metrics="actual_average_demand_mw,forecast_average_demand_mw", unit="MW", grain="HOURLY",
         null_rule="NULL until a complete RT actual exists", methodology_owner="Ask Bhalo",
         sign_semantics="Positive means realized demand exceeded the forecast."),
    dict(metric_slug="average_absolute_error_mw", classification=DERIVED,
         formula="ABS(average_forecast_error_mw)", formula_version="1.0.0",
         input_metrics="average_forecast_error_mw", unit="MW", grain="HOURLY", methodology_owner="Ask Bhalo"),
    dict(metric_slug="average_ape_pct", classification=DERIVED,
         formula="ABS(average_forecast_error_mw) / actual_average_demand_mw * 100", formula_version="1.0.0",
         input_metrics="average_forecast_error_mw,actual_average_demand_mw", unit="percent", grain="HOURLY",
         denominator_rule="actual_average_demand_mw = 0 -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="peak_forecast_error_mw", classification=DERIVED,
         formula="actual_peak_demand_mw - forecast_peak_demand_mw", formula_version="1.0.0",
         input_metrics="actual_peak_demand_mw,forecast_peak_demand_mw", unit="MW", grain="HOURLY",
         null_rule="NULL outside Peak publisher horizon", methodology_owner="Ask Bhalo",
         sign_semantics="Positive means realized peak exceeded the peak forecast."),
    dict(metric_slug="forecast_improvement_mw", classification=DERIVED,
         formula="ABS(first_available_forecast - actual) - ABS(last_pre_delivery_forecast - actual)",
         formula_version="1.0.0", input_metrics="forecast_average_demand_mw,actual_average_demand_mw",
         unit="MW", grain="HOURLY", methodology_owner="Ask Bhalo",
         sign_semantics="Positive means the later forecast moved closer to actual."),
    dict(metric_slug="fsa_consumption_mwh", classification=DERIVED,
         formula="total_consumption_kwh / 1000", formula_version="1.0.0",
         input_fields="total_consumption_kwh", unit="MWh", grain="HOURLY", methodology_owner="Ask Bhalo"),
    dict(metric_slug="share_of_reported_small_customer_load_pct", classification=DERIVED,
         formula="group_consumption_kwh / total_reported_FSA_consumption_kwh * 100", formula_version="1.0.0",
         input_fields="total_consumption_kwh", unit="percent", grain="as_grouped",
         denominator_rule="zero_or_null -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="fsa_peak_to_average_ratio", classification=DERIVED,
         formula="MAX(hourly_consumption_kwh) / AVG(hourly_consumption_kwh)", formula_version="1.0.0",
         input_fields="total_consumption_kwh", unit="ratio", grain="as_grouped",
         denominator_rule="zero_or_null -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="sector_share_pct", classification=DERIVED,
         formula="sector_mwh / SUM(leaf_sector_mwh) * 100", formula_version="1.0.0",
         input_fields="reported_load_mwh", unit="percent", grain="MONTHLY",
         denominator_rule="zero_or_null -> NULL", aggregation_rule="LEAF_SECTOR only",
         methodology_owner="Ask Bhalo"),
    dict(metric_slug="sector_mom_growth_pct", classification=DERIVED,
         formula="(current_sector_mwh - previous_sector_mwh) / previous_sector_mwh * 100",
         formula_version="1.0.0", input_fields="reported_load_mwh", unit="percent", grain="MONTHLY",
         denominator_rule="zero_or_null previous -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="ontario_demand_mom_growth_pct", classification=DERIVED,
         formula="(current_demand_mwh - previous_demand_mwh) / previous_demand_mwh * 100",
         formula_version="1.0.0", input_metrics="ontario_demand_mwh", unit="percent", grain="MONTHLY",
         denominator_rule="zero_or_null previous -> NULL",
         join_rule="complete monthly Ontario Demand energy only", methodology_owner="Ask Bhalo"),
    dict(metric_slug="relative_growth_differential_pct", classification=DERIVED,
         formula="sector_mom_growth_pct - ontario_demand_mom_growth_pct", formula_version="1.0.0",
         input_metrics="sector_mom_growth_pct,ontario_demand_mom_growth_pct", unit="percent", grain="MONTHLY",
         methodology_owner="Ask Bhalo"),
    dict(metric_slug="realized_demand_deviation_mw", classification=DERIVED,
         formula="actual_average_demand_mw - forecast_average_demand_mw", formula_version="1.0.0",
         input_metrics="actual_average_demand_mw,forecast_average_demand_mw", unit="MW", grain="HOURLY",
         methodology_owner="Ask Bhalo"),
    dict(metric_slug="average_demand_forecast_mae_mw", classification=DERIVED,
         formula="AVG(average_absolute_error_mw)", formula_version="1.0.0",
         input_metrics="average_absolute_error_mw", unit="MW", grain="PERIOD",
         aggregation_rule="mean of entitled evaluated hours", methodology_owner="Ask Bhalo"),
    dict(metric_slug="peak_absolute_error_mw", classification=DERIVED,
         formula="ABS(peak_forecast_error_mw)", formula_version="1.0.0",
         input_metrics="peak_forecast_error_mw", unit="MW", grain="HOURLY", methodology_owner="Ask Bhalo"),
    dict(metric_slug="peak_ape_pct", classification=DERIVED,
         formula="ABS(peak_forecast_error_mw) / actual_peak_demand_mw * 100", formula_version="1.0.0",
         input_metrics="peak_forecast_error_mw,actual_peak_demand_mw", unit="percent", grain="HOURLY",
         denominator_rule="actual_peak_demand_mw = 0 -> NULL", methodology_owner="Ask Bhalo"),
]

DERIVED_BY_CODE = {
    1: "actual_average_demand_mw,average_forecast_error_mw,average_absolute_error_mw,average_ape_pct",
    2: "actual_peak_demand_mw,peak_forecast_error_mw,peak_absolute_error_mw,peak_ape_pct",
    3: "forecast_improvement_mw,first_available_forecast,latest_forecast,last_pre_delivery_forecast",
    4: "actual_average_demand_mw,realized_demand_deviation_mw",
    5: "fsa_consumption_mwh,share_of_reported_small_customer_load_pct,fsa_peak_to_average_ratio",
    6: "sector_share_pct,sector_mom_growth_pct,ontario_demand_mom_growth_pct,relative_growth_differential_pct",
}

PUBLISHED_BY_CODE = {
    1: "forecast_average_demand_mw",
    2: "forecast_peak_demand_mw",
    3: "forecast_ontario_demand_mw,forecast_average_demand_mw,forecast_peak_demand_mw",
    4: "forecast_ontario_demand_mw,forecast_total_supply_mw,forecast_total_requirement_mw,forecast_capacity_excess_shortfall_mw,forecast_energy_capacity_excess_shortfall_mwh",
    5: "total_consumption_kwh,premise_count",
    6: "industrial_sector_load_mwh,directly_connected_load_mwh",
}


def seed_increment_033(session: Session) -> None:
    for spec in TRACK_A_METRICS:
        validate_metric_spec(spec)
        _upsert_metric(session, spec)
    allowed = {c.key for c in MetricFormula.__table__.columns} - {"id", "created_at", "updated_at"}
    for spec in TRACK_A_FORMULAS:
        data = {k: v for k, v in spec.items() if k in allowed}
        row = session.scalar(
            select(MetricFormula).where(
                MetricFormula.metric_slug == data["metric_slug"],
                MetricFormula.formula_version == data["formula_version"],
            )
        )
        if row is None:
            session.add(MetricFormula(**data))
        else:
            for key, value in data.items():
                setattr(row, key, value)
    for code, derived in DERIVED_BY_CODE.items():
        product = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_code == code))
        if product is None:
            continue
        product.derived_metrics = derived
        product.published_metrics = PUBLISHED_BY_CODE[code]
        if code == 5:
            product.canonical_products = "fsa_small_customer_consumption_hourly (supporting)"
            product.known_limitations = (
                "Residential and GS <50 kW only. Not system Ontario Demand. "
                "Privacy-aggregated geography is retained. Missing/suppressed is not zero."
            )
        if code == 6:
            product.canonical_products = "industrial_load_sector_monthly (supporting)"
            product.known_limitations = (
                "Sector assignment is approximate. Directly Connected Load is a publisher total, "
                "not the sum of sector rows. Ontario Demand comparison requires a complete month."
            )
    vintage = session.scalar(
        select(CanonicalPhysicalAsset).where(CanonicalPhysicalAsset.slug == "demand_forecast_hourly_vintage")
    )
    if vintage is not None:
        vintage.physical_table = "cur_demand_forecast_hourly_vintage"
        vintage.lifecycle = "ACTIVE"
        vintage.notes = "Adequacy3 vintages retained immutably. Peak after lead day 10 is EXPECTED_PARTIAL."
    _ensure_track_a_datasets(session)
    _upsert_track_a_mappings(session)
    _seed_rt_interval_selection_contract(session)
    session.flush()


def _seed_rt_interval_selection_contract(session: Session) -> None:
    spec = dict(
        id="rt_ontario_demand_unique_interval",
        name="RT Ontario Demand unique market-interval hourly actual",
        description=(
            "Select one certified Real-time Totals Ontario Demand observation per "
            "(market_date, hour_ending, interval_number). Publication history is retained. "
            "COMPLETE requires the expected 12-interval identity set, not count >= 12."
        ),
        version="1.1.0",
        code_reference="data_platform/canonical/demand_actual.py",
        active=True,
        origin="ASK_BHALO_TRANSFORMATION",
    )
    row = session.get(Transformation, spec["id"])
    if row is None:
        session.add(Transformation(**spec))
    else:
        for key, value in spec.items():
            if key != "id":
                setattr(row, key, value)


TRACK_A_DATASETS = (
    dict(
        slug="ieso_adequacy3",
        name="Adequacy Report",
        description="IESO Adequacy3 forecast vintages. Every public XML version is retained.",
        topic="system_adequacy",
        source_url="https://reports-public.ieso.ca/public/Adequacy3/",
        public_report_base_url="https://reports-public.ieso.ca/public/Adequacy3/",
        source_format="xml",
        expected_frequency="intra_day",
        identity_key="ieso:dir:Adequacy3",
        canonical_source_name="Adequacy3",
        report_description_url="https://reports-public.ieso.ca/docrefs/helpfile/Adequacy3_h2.pdf",
        data_grain="forecast vintage × delivery hour",
        source_retention_type="ROLLING_PUBLIC_WINDOW",
    ),
    dict(
        slug="ieso_hourly_consumption_by_fsa",
        name="Hourly Electricity Consumption by Forward Sortation Area",
        description="Monthly ZIP of hourly small-customer consumption by FSA, customer type and price plan.",
        topic="small_customer_load",
        source_url="https://reports-public.ieso.ca/public/HourlyConsumptionByFSA/",
        public_report_base_url="https://reports-public.ieso.ca/public/HourlyConsumptionByFSA/",
        source_format="zip",
        expected_frequency="monthly",
        identity_key="ieso:dir:HourlyConsumptionByFSA",
        canonical_source_name="Hourly Electricity Consumption by FSA",
        data_grain="hour × geography × customer type × price plan",
        source_retention_type="MONTHLY_ARCHIVE",
    ),
    dict(
        slug="ieso_industrial_load_by_sector",
        name="Industrial Load by Sector",
        description="Monthly industrial load by sector. Directly Connected Load is a distinct publisher total.",
        topic="industrial_load",
        source_url="https://reports-public.ieso.ca/public/IndustrLoadBySector/",
        public_report_base_url="https://reports-public.ieso.ca/public/IndustrLoadBySector/",
        source_format="xml",
        expected_frequency="monthly",
        identity_key="ieso:dir:IndustrLoadBySector",
        canonical_source_name="Industrial Load by Sector",
        data_grain="report month × hour × sector",
        source_retention_type="MONTHLY_ARCHIVE",
    ),
)

EXTRA_ADEQUACY_MAPPINGS = [
    ("forecast_created_at", "DocHeader/CreatedAt"),
    ("delivery_date", "DocBody/DeliveryDate"),
    ("delivery_hour", "Demand/DeliveryHour"),
    ("forecast_total_supply_mw", SOURCE_FIELD_NAMES["forecast_total_supply_mw"]),
    ("forecast_total_requirement_mw", SOURCE_FIELD_NAMES["forecast_total_requirement_mw"]),
    ("forecast_capacity_excess_shortfall_mw", SOURCE_FIELD_NAMES["forecast_capacity_excess_shortfall_mw"]),
    ("forecast_energy_capacity_excess_shortfall_mwh", SOURCE_FIELD_NAMES["forecast_energy_capacity_excess_shortfall_mwh"]),
    ("wind_embedded_forecast_mw", SOURCE_FIELD_NAMES["wind_embedded_forecast_mw"]),
    ("solar_embedded_forecast_mw", SOURCE_FIELD_NAMES["solar_embedded_forecast_mw"]),
]


def _ensure_track_a_datasets(session: Session) -> None:
    ieso = session.scalar(select(Publisher).where(Publisher.slug == "ieso"))
    if ieso is None:
        return
    for spec in TRACK_A_DATASETS:
        existing = session.scalar(select(SourceDataset).where(SourceDataset.slug == spec["slug"]))
        if existing is None:
            by_url = session.scalar(
                select(SourceDataset).where(SourceDataset.public_report_base_url == spec["public_report_base_url"])
            )
            if by_url is not None:
                existing = by_url
        if existing is None:
            session.add(
                SourceDataset(
                    publisher_id=ieso.id,
                    slug=spec["slug"],
                    name=spec["name"],
                    description=spec["description"],
                    domain="energy",
                    topic=spec["topic"],
                    jurisdiction="ontario",
                    geographic_coverage="Ontario",
                    source_url=spec["source_url"],
                    access_method="http_get",
                    source_format=spec["source_format"],
                    expected_frequency=spec["expected_frequency"],
                    licence_name="IESO public data",
                    licence_url="https://www.ieso.ca/en/Power-Data/Data-Directory",
                    authoritative_status="authoritative",
                    ingestion_priority=20,
                    active=True,
                    public_report_base_url=spec["public_report_base_url"],
                    identity_key=spec["identity_key"],
                    canonical_source_name=spec["canonical_source_name"],
                    report_description_url=spec.get("report_description_url"),
                    data_grain=spec["data_grain"],
                    source_retention_type=spec["source_retention_type"],
                    market_timezone="EST",
                    reporting_calendar="ieso_hour_ending_1_24",
                    productization_status="contracted",
                )
            )
        else:
            existing.public_report_base_url = existing.public_report_base_url or spec["public_report_base_url"]
            existing.identity_key = existing.identity_key or spec["identity_key"]
            existing.canonical_source_name = existing.canonical_source_name or spec["canonical_source_name"]


def _upsert_mapping(session: Session, *, product: str, field: str, identity: str, source_field: str, notes: str) -> None:
    row = session.scalar(
        select(SourceFieldMapping).where(
            SourceFieldMapping.canonical_product == product,
            SourceFieldMapping.canonical_field == field,
            SourceFieldMapping.source_dataset_identity == identity,
        )
    )
    payload = dict(
        publisher="ieso",
        source_dataset_identity=identity,
        source_field_name=source_field,
        canonical_product=product,
        canonical_field=field,
        verification_status="VERIFIED",
        verified_from="Live IESO source 2026-08-26",
        notes=notes,
    )
    if row is None:
        session.add(SourceFieldMapping(**payload))
    else:
        for key, value in payload.items():
            setattr(row, key, value)


def _upsert_track_a_mappings(session: Session) -> None:
    for field, source_field in EXTRA_ADEQUACY_MAPPINGS:
        _upsert_mapping(
            session,
            product="demand_forecast_actual_hourly",
            field=field,
            identity="ieso:dir:Adequacy3",
            source_field=source_field,
            notes="Verified from live Adequacy3 XML. Not inferred from snake_case.",
        )
    for field, source_field in (
        ("total_consumption_kwh", "TOTAL_CONSUMPTION"),
        ("premise_count", "PREMISE_COUNT"),
        ("geographic_area_code", "FSA"),
        ("customer_type", "CUSTOMER_TYPE"),
        ("price_plan", "PRICE_PLAN"),
    ):
        _upsert_mapping(
            session,
            product="fsa_small_customer_consumption_hourly",
            field=field,
            identity="ieso:dir:HourlyConsumptionByFSA",
            source_field=source_field,
            notes="Verified from PUB_HourlyConsumptionByFSA CSV header.",
        )
    for field, source_field in (
        ("reported_load_mwh", "Qty* sector quantities"),
        ("directly_connected_load_mwh", "QtyDirectConnect"),
        ("sector_id", "Qty* tag"),
    ):
        _upsert_mapping(
            session,
            product="industrial_load_sector_monthly",
            field=field,
            identity="ieso:dir:IndustrLoadBySector",
            source_field=source_field,
            notes="Verified from live Industrial Load XML. Directly Connected Load is not SUM(sectors).",
        )
