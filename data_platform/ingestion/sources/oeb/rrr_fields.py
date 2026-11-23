"""Verified live OEB RRR field maps. Names were read from 2024-2 Access XML."""

from __future__ import annotations

IDENTITY_212 = "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-212-market-monitoring"
IDENTITY_2154 = "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2154-demand-and-revenue"
IDENTITY_2155 = "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2155-utility"
IDENTITY_2142 = "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2142-system-reliability"
IDENTITY_2141 = "oeb:opendata:electricity-reporting-record-keeping-requirements-rrr-section-2141-reporting-service"

RRR_TARGETS = {
    "oeb-rrr-212": {
        "adapter_key": "oeb-rrr-212",
        "identity_key": IDENTITY_212,
        "family": "customers_connections",
        "blank_to_zero": False,
        "grain": "distributor × year × generic rate class × customers-or-connections",
        "storage_prefix": "raw/oeb/rrr_212",
        "canonical_asset": "oeb_distributor_customer_connection_annual",
    },
    "oeb-rrr-2154": {
        "adapter_key": "oeb-rrr-2154",
        "identity_key": IDENTITY_2154,
        "family": "demand_consumption",
        "blank_to_zero": True,
        "grain": "distributor × year × generic rate class × customers-or-connections",
        "storage_prefix": "raw/oeb/rrr_2154",
        "canonical_asset": "oeb_distributor_demand_consumption_annual",
    },
    "oeb-rrr-2155": {
        "adapter_key": "oeb-rrr-2155",
        "identity_key": IDENTITY_2155,
        "family": "utility_characteristics",
        "blank_to_zero": True,
        "grain": "distributor × year",
        "storage_prefix": "raw/oeb/rrr_2155",
        "canonical_asset": "oeb_distributor_demand_consumption_annual",
    },
    "oeb-rrr-2142": {
        "adapter_key": "oeb-rrr-2142",
        "identity_key": IDENTITY_2142,
        "family": "reliability",
        "blank_to_zero": True,
        "grain": "distributor × year × cause of interruption",
        "storage_prefix": "raw/oeb/rrr_2142",
        "canonical_asset": "oeb_distributor_reliability_annual",
    },
    "oeb-rrr-2141": {
        "adapter_key": "oeb-rrr-2141",
        "identity_key": IDENTITY_2141,
        "family": "service_quality",
        "blank_to_zero": False,
        "grain": "distributor × year",
        "storage_prefix": "raw/oeb/rrr_2141",
        "canonical_asset": "oeb_distributor_service_quality_annual",
    },
}

# source_field_name -> (canonical_field, unit, is_measure)
FIELD_MAPS: dict[str, dict[str, tuple[str, str | None, bool]]] = {
    IDENTITY_212: {
        "Current_Company_Name": ("current_company_name", None, False),
        "Historical_Company_Name": ("historical_company_name", None, False),
        "Year": ("reporting_year", "year", False),
        "Rate_Class": ("generic_rate_class", None, False),
        "Customer_or_Connections": ("customer_or_connections", None, False),
        "Total_Customers_or_Connections": ("total_customers_or_connections", "count", True),
    },
    IDENTITY_2154: {
        "Current_Company_Name": ("current_company_name", None, False),
        "Historical_Company_Name": ("historical_company_name", None, False),
        "Year": ("reporting_year", "year", False),
        "Customer_or_Connections": ("customer_or_connections", None, False),
        "Rate_Class_-_Generic": ("generic_rate_class", None, False),
        "Annual_Billings_-_USoA_4080_-_Dollars": ("annual_billings_usoa_4080_dollars", "CAD", True),
        "Metered_Consumption_in_kWh_": ("metered_consumption_kwh", "kWh", True),
        "Demand_in_kW": ("billing_demand_kw", "kW", True),
    },
    IDENTITY_2155: {
        "Current_Company_Name": ("current_company_name", None, False),
        "Historical_Company_Name": ("historical_company_name", None, False),
        "Year": ("reporting_year", "year", False),
        "Service_Area_-_Urban_-_Square_Kilometers": ("service_area_urban_km2", "km2", True),
        "Service_Area_-_Rural_-_Square_Kilometers": ("service_area_rural_km2", "km2", True),
        "Service_Area_-_Total_-_Square_Kilometers": ("service_area_total_km2", "km2", True),
        "Winter_Peak_Load_With_Embedded_Generation_-_kW": ("winter_peak_load_with_eg_kw", "kW", True),
        "Summer_Peak_Load_With_Embedded_Generation_-_kW": ("summer_peak_load_with_eg_kw", "kW", True),
        "Average_Peak_Load_With_Embedded_Generation_-_kW": ("average_peak_load_with_eg_kw", "kW", True),
        "Average_Load_Factor_With_Embedded_Generation_-_Percentage": ("load_factor_with_eg_pct", "percent", True),
        "Winter_Peak_Load_Without_Embedded_Generation_-_kW": ("winter_peak_load_without_eg_kw", "kW", True),
        "Summer_Peak_Load_Without_Embedded_Generation_-_kW": ("summer_peak_load_without_eg_kw", "kW", True),
        "Average_Peak_Load_Without_Embedded_Generation_-_kW": ("average_peak_load_without_eg_kw", "kW", True),
        "Average_Load_Factor_Without_Embedded_Generation_-_Percentage": ("load_factor_without_eg_pct", "percent", True),
        "Total_Circuit_Kilometers_of_Line": ("total_circuit_km", "km", True),
        "Total_Overhead_Circuit_Kilometers_of_Line": ("overhead_circuit_km", "km", True),
        "Total_Underground_Circuit_Kilometers_of_Line": ("underground_circuit_km", "km", True),
    },
    IDENTITY_2142: {
        "Current_Company_Name": ("current_company_name", None, False),
        "Historical_Company_Name": ("historical_company_name", None, False),
        "Year": ("reporting_year", "year", False),
        "Cause_of_Interruption": ("cause_of_interruption", None, False),
        "Average_Number_of_Customers_Served": ("average_customers_served", "count", True),
        "Number_of_Interruptions_from_Major_Events": ("interruptions_major_events", "count", True),
        "Number_of_Customer_Interruptions_from_Major_Events": ("customer_interruptions_major_events", "count", True),
        "Number_of_Customer-Hours_of_Interruptions_from_Major_Events": ("customer_hours_major_events", "hours", True),
        "SAIFI_from_Major_Events": ("saifi_major_events", "interruptions_per_customer", True),
        "SAIDI_from_Major_Events": ("saidi_major_events", "hours_per_customer", True),
        "Number_of_Interruptions_from_Non-Major_Events": ("interruptions_non_major_events", "count", True),
        "Number_of_Customer_Interruptions_from_Non-Major_Events": ("customer_interruptions_non_major_events", "count", True),
        "Number_of_Customer-Hours_of_Interruptions_from_Non-Major_Events": ("customer_hours_non_major_events", "hours", True),
        "SAIFI_from_Non-Major_Events": ("saifi_non_major_events", "interruptions_per_customer", True),
        "SAIDI_from_Non-Major_Events": ("saidi_non_major_events", "hours_per_customer", True),
        "Total_Number_of_Interruptions": ("interruption_count", "count", True),
        "Total_Number_of_Customer_Interruptions": ("customer_interruptions", "count", True),
        "Total_Number_of_Customer-Hours_of_Interruptions": ("customer_hours", "hours", True),
        "Total_SAIFI": ("saifi_total", "interruptions_per_customer", True),
        "Total_SAIDI": ("saidi_total", "hours_per_customer", True),
    },
    IDENTITY_2141: {
        "Current_Company_Name_": ("current_company_name", None, False),
        "Historical_Company_Name": ("historical_company_name", None, False),
        "Year": ("reporting_year", "year", False),
        "Low_Voltage_Connections_-_Percentage": ("lv_connections_pct", "percent", True),
        "High_Voltage_Connections_-_Percentage": ("hv_connections_pct", "percent", True),
        "Telephone_Accessibility_-_Percentage": ("telephone_accessibility_pct", "percent", True),
        "Appointments_Met_-_Percentage": ("appointments_met_pct", "percent", True),
        "Written_Response_to_Enquiries_-_Percentage": ("written_response_pct", "percent", True),
        "Reconnection_Performance_Standards_-_Percentage": ("reconnection_pct", "percent", True),
        "Emergency_Urban_Response_-_Percentage": ("emergency_urban_response_pct", "percent", True),
        "Telephone_Call_Abandon_Rate_-_Percentage": ("telephone_abandon_pct", "percent", True),
        "Appointments_Scheduling_-_Percentage": ("appointments_scheduling_pct", "percent", True),
        "Rescheduling_a_Missed_Appointment_-_Percentage": ("reschedule_missed_appointment_pct", "percent", True),
        "New_Micro-embedded_Generation_Facilities_Connected_-_Percentage": ("micro_embedded_generation_pct", "percent", True),
    },
}

DIMENSION_FIELDS = {
    "Current_Company_Name",
    "Current_Company_Name_",
    "Historical_Company_Name",
    "Year",
    "Rate_Class",
    "Rate_Class_-_Generic",
    "Customer_or_Connections",
    "Cause_of_Interruption",
}

RATE_CLASS_SYNONYMS = {
    "residential": "Residential",
    "gs < 50 kw": "General Service < 50 kW",
    "gs <50 kw": "General Service < 50 kW",
    "general service < 50 kw": "General Service < 50 kW",
    "gs >= 50 kw": "General Service >= 50 kW",
    "gs ≥ 50 kw": "General Service >= 50 kW",
    "gs > 50 kw": "General Service >= 50 kW",
    "general service >= 50 kw": "General Service >= 50 kW",
    "general service > 50 kw": "General Service >= 50 kW",
    "large user": "Large User",
    "embedded distributor(s)": "Embedded Distributor(s)",
    "embedded distributor": "Embedded Distributor(s)",
    "sentinel lighting": "Sentinel Lighting Connections",
    "sentinel lighting connections": "Sentinel Lighting Connections",
    "street lighting": "Street Lighting Connections",
    "street lighting connections": "Street Lighting Connections",
    "unmetered scattered load": "Unmetered Scattered Load Connections",
    "unmetered scattered load connections": "Unmetered Scattered Load Connections",
    "sub transmission": "Sub Transmission Customers",
    "sub-transmission": "Sub Transmission Customers",
    "sub transmission customers": "Sub Transmission Customers",
}


def normalize_rate_class_label(value: str | None) -> str | None:
    if not value:
        return None
    return RATE_CLASS_SYNONYMS.get(value.casefold().strip(), value.strip())
