"""Physical-field profiles for prioritized OEB sources. Profiling ≠ productization."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.governance.zero_semantics import UNKNOWN_ZERO_ORIGIN
from data_platform.metadata.dictionary import register_source_field
from data_platform.models.lineage import Transformation
from data_platform.models.organization import PublisherTransformation, SourceValueSemantics
from data_platform.models.source import Publisher, SourceDataset

PRIORITY_PROFILES: dict[str, dict] = {
    "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-212-market-monitoring": {
        "grain": "distributor × year × generic rate class × customers-or-connections",
        "blank_to_zero": False,
        "fields": [
            ("Current_Company_Name", "current_company_name", "string", None, True, False, False, "Current legal/operating name in the published RRR file."),
            ("Historical_Company_Name", "historical_company_name", "string", None, False, True, False, "Name used in the reporting year. May differ after mergers."),
            ("Year", "reporting_year", "integer", "year", True, True, False, "RRR reporting year."),
            ("Rate_Class", "generic_rate_class", "string", None, False, True, False, "Generic rate class. Detailed utility classes omitted for confidentiality."),
            ("Customer_or_Connections", "customer_or_connections", "string", None, False, True, False, "Whether the count is customers or connections."),
            ("Total_Customers_or_Connections", "total_customers_or_connections", "integer", "count", False, False, True, "Count of customers or connections."),
        ],
    },
    "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2154-demand-and-revenue": {
        "grain": "distributor × year × generic rate class × customers-or-connections",
        "blank_to_zero": True,
        "fields": [
            ("Current_Company_Name", "current_company_name", "string", None, True, False, False, "Current distributor name."),
            ("Historical_Company_Name", "historical_company_name", "string", None, False, True, False, "Historical distributor name for the reporting year."),
            ("Year", "reporting_year", "integer", "year", True, True, False, "RRR reporting year."),
            ("Customer_or_Connections", "customer_or_connections", "string", None, False, True, False, "Customers versus connections grain."),
            ("Rate_Class_-_Generic", "generic_rate_class", "string", None, False, True, False, "Generic rate class."),
            ("Annual_Billings_-_USoA_4080_-_Dollars", "annual_billings_usoa_4080_dollars", "number", "CAD", False, False, True, "Annual billings (USoA 4080) in dollars."),
            ("Metered_Consumption_in_kWh_", "metered_consumption_kwh", "number", "kWh", False, False, True, "Metered consumption in kWh. Related to, not equal to, IESO demand MW."),
            ("Demand_in_kW", "billing_demand_kw", "number", "kW", False, False, True, "Billing / distribution demand in kW. Not IESO Ontario Demand MW."),
        ],
    },
    "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2155-utility": {
        "grain": "distributor × year",
        "blank_to_zero": True,
        "fields": [
            ("Current_Company_Name", "current_company_name", "string", None, True, False, False, "Current distributor name."),
            ("Historical_Company_Name", "historical_company_name", "string", None, False, True, False, "Historical distributor name."),
            ("Year", "reporting_year", "integer", "year", True, True, False, "RRR reporting year. Primary/secondary circuit split after 2019."),
            ("Service_Area_-_Urban_-_Square_Kilometers", "service_area_urban_km2", "number", "km2", False, False, True, "Licensed urban service area."),
            ("Service_Area_-_Rural_-_Square_Kilometers", "service_area_rural_km2", "number", "km2", False, False, True, "Licensed rural service area."),
            ("Service_Area_-_Total_-_Square_Kilometers", "service_area_total_km2", "number", "km2", False, False, True, "Licensed service area total."),
            ("Winter_Peak_Load_With_Embedded_Generation_-_kW", "winter_peak_load_with_eg_kw", "number", "kW", False, False, True, "Winter peak with embedded generation."),
            ("Summer_Peak_Load_With_Embedded_Generation_-_kW", "summer_peak_load_with_eg_kw", "number", "kW", False, False, True, "Summer peak with embedded generation."),
            ("Average_Peak_Load_With_Embedded_Generation_-_kW", "average_peak_load_with_eg_kw", "number", "kW", False, False, True, "Average peak with embedded generation."),
            ("Average_Load_Factor_With_Embedded_Generation_-_Percentage", "load_factor_with_eg_pct", "number", "percent", False, False, True, "Load factor with embedded generation."),
            ("Winter_Peak_Load_Without_Embedded_Generation_-_kW", "winter_peak_load_without_eg_kw", "number", "kW", False, False, True, "Winter peak without embedded generation."),
            ("Summer_Peak_Load_Without_Embedded_Generation_-_kW", "summer_peak_load_without_eg_kw", "number", "kW", False, False, True, "Summer peak without embedded generation."),
            ("Average_Peak_Load_Without_Embedded_Generation_-_kW", "average_peak_load_without_eg_kw", "number", "kW", False, False, True, "Average peak without embedded generation."),
            ("Average_Load_Factor_Without_Embedded_Generation_-_Percentage", "load_factor_without_eg_pct", "number", "percent", False, False, True, "Load factor without embedded generation."),
            ("Total_Circuit_Kilometers_of_Line", "total_circuit_km", "number", "km", False, False, True, "Total circuit kilometres."),
            ("Total_Overhead_Circuit_Kilometers_of_Line", "overhead_circuit_km", "number", "km", False, False, True, "Overhead circuit kilometres."),
            ("Total_Underground_Circuit_Kilometers_of_Line", "underground_circuit_km", "number", "km", False, False, True, "Underground circuit kilometres."),
        ],
    },
    "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2142-system-reliability": {
        "grain": "distributor × year × cause of interruption",
        "blank_to_zero": True,
        "fields": [
            ("Current_Company_Name", "current_company_name", "string", None, True, False, False, "Current distributor name."),
            ("Historical_Company_Name", "historical_company_name", "string", None, False, True, False, "Historical distributor name."),
            ("Year", "reporting_year", "integer", "year", True, True, False, "RRR reporting year."),
            ("Cause_of_Interruption", "cause_of_interruption", "string", None, False, True, False, "Interruption cause category."),
            ("Average_Number_of_Customers_Served", "average_customers_served", "number", "count", False, False, True, "Average customers served."),
            ("Total_SAIFI", "saifi_total", "number", "interruptions_per_customer", False, False, True, "SAIFI including major events unless filtered by cause."),
            ("Total_SAIDI", "saidi_total", "number", "hours_per_customer", False, False, True, "SAIDI including major events unless filtered by cause."),
            ("SAIFI_from_Major_Events", "saifi_major_events", "number", "interruptions_per_customer", False, False, True, "SAIFI from major events."),
            ("SAIDI_from_Major_Events", "saidi_major_events", "number", "hours_per_customer", False, False, True, "SAIDI from major events."),
            ("SAIFI_from_Non-Major_Events", "saifi_non_major_events", "number", "interruptions_per_customer", False, False, True, "SAIFI excluding major events."),
            ("SAIDI_from_Non-Major_Events", "saidi_non_major_events", "number", "hours_per_customer", False, False, True, "SAIDI excluding major events."),
        ],
    },
    "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2141-reporting-service": {
        "grain": "distributor × year",
        "blank_to_zero": False,
        "fields": [
            ("Current_Company_Name_", "current_company_name", "string", None, True, False, False, "Current distributor name (source field has a trailing underscore)."),
            ("Historical_Company_Name", "historical_company_name", "string", None, False, True, False, "Historical distributor name."),
            ("Year", "reporting_year", "integer", "year", True, True, False, "RRR reporting year."),
            ("Low_Voltage_Connections_-_Percentage", "lv_connections_pct", "number", "percent", False, False, True, "Low voltage new-service connections within standard."),
            ("High_Voltage_Connections_-_Percentage", "hv_connections_pct", "number", "percent", False, False, True, "High voltage new-service connections within standard."),
            ("Telephone_Accessibility_-_Percentage", "telephone_accessibility_pct", "number", "percent", False, False, True, "Telephone accessibility within standard."),
            ("Appointments_Met_-_Percentage", "appointments_met_pct", "number", "percent", False, False, True, "Appointments met within standard."),
            ("Written_Response_to_Enquiries_-_Percentage", "written_response_pct", "number", "percent", False, False, True, "Written enquiry responses within standard."),
            ("Reconnection_Performance_Standards_-_Percentage", "reconnection_pct", "number", "percent", False, False, True, "Reconnections within standard."),
        ],
    },
    "oeb:opendata:electricity-and-natural-gas-distributors-service-areas-mapping-data": {
        "grain": "GIS polygon features for current licensed service areas",
        "blank_to_zero": False,
        "fields": [
            ("electricity_service_area_zip", "electricity_service_area_zip", "binary", None, False, False, False, "Current electricity distributor service-area shapefile archive."),
            ("natural_gas_service_area_zip", "natural_gas_service_area_zip", "binary", None, False, False, False, "Current natural gas distributor service-area shapefile archive."),
        ],
    },
}


def profile_priority_oeb_sources(session: Session) -> None:
    publisher = session.scalar(select(Publisher).where(Publisher.slug == "oeb"))
    if publisher is None:
        return
    for identity, spec in PRIORITY_PROFILES.items():
        dataset = session.scalar(select(SourceDataset).where(SourceDataset.identity_key == identity))
        if dataset is None:
            continue
        dataset.profiling_status = "profiled"
        if dataset.productization_status in {"discovered", "catalogued"}:
            dataset.productization_status = "profiled"
        dataset.data_grain = spec["grain"]
        apply_blank = spec["blank_to_zero"] or "populated with zeros" in (dataset.description or "").lower() or "populated with zeros" in (dataset.notes or "").lower()
        if apply_blank:
            _ensure_blank_to_zero(session, publisher.id, dataset)
        for source_name, canonical, dtype, unit, is_key, is_dim, is_measure, definition in spec["fields"]:
            zero = UNKNOWN_ZERO_ORIGIN if apply_blank and is_measure else None
            register_source_field(
                session,
                source_dataset_id=dataset.id,
                spec={
                    "source_field_name": source_name,
                    "canonical_field_name": canonical,
                    "display_name": source_name.replace("_", " "),
                    "description": definition,
                    "physical_data_type": dtype,
                    "canonical_data_type": dtype,
                    "unit": unit,
                    "nullable": False,
                    "grain": spec["grain"],
                    "source_definition": definition,
                    "canonical_definition": definition,
                    "is_key": is_key,
                    "is_dimension": is_dim,
                    "is_measure": is_measure,
                    "quality_criticality": "critical" if is_key or is_measure else "standard",
                    "zero_semantics": zero,
                },
            )


def _ensure_blank_to_zero(session: Session, publisher_id, dataset: SourceDataset) -> None:
    existing = session.scalar(
        select(PublisherTransformation).where(
            PublisherTransformation.source_dataset_id == dataset.id,
            PublisherTransformation.transformation_kind == "BLANK_TO_ZERO",
        )
    )
    statement = "The data points that were left blank by distributors have been populated with zeros."
    transform = session.get(Transformation, "oeb_blank_to_zero")
    if existing is None:
        session.add(
            PublisherTransformation(
                publisher_id=publisher_id,
                source_dataset_id=dataset.id,
                origin="SOURCE_PUBLISHER_TRANSFORMATION",
                transformation_kind="BLANK_TO_ZERO",
                statement=statement,
                source_page_url=dataset.source_url,
                lineage_transformation_id=transform.id if transform else None,
            )
        )
    sem = session.scalar(
        select(SourceValueSemantics).where(
            SourceValueSemantics.source_dataset_id == dataset.id,
            SourceValueSemantics.status == UNKNOWN_ZERO_ORIGIN,
        )
    )
    if sem is None:
        session.add(
            SourceValueSemantics(
                source_dataset_id=dataset.id,
                source_field_name=None,
                status=UNKNOWN_ZERO_ORIGIN,
                applies_to="zero_values",
                notes=(
                    "Published zeros may be reported zeros or OEB-imputed blanks. "
                    "Ask Bhalo retains 0 and does not convert to NULL."
                ),
            )
        )
    extra = " Publisher blank-to-zero applies."
    if extra.strip() not in (dataset.notes or ""):
        dataset.notes = (dataset.notes or "") + extra
