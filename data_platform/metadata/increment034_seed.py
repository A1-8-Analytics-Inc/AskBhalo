"""Increment 03.4 Track B1 metrics, mappings, datasets, and C08/C09 asset activation."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.governance.classifications import DERIVED, PUBLISHED, validate_metric_spec
from data_platform.ingestion.sources.ieso.intertie_schedule_flow_parser import SOURCE_FIELD_NAMES as ISF_FIELDS
from data_platform.ingestion.sources.ieso.tra_parser import LMP_SOURCE_FIELDS, TRA_SOURCE_FIELDS, TTC_SOURCE_FIELDS
from data_platform.ingestion.sources.ieso.ttdc_parser import SOURCE_FIELD_NAMES as TTDC_FIELDS
from data_platform.ingestion.sources.ieso.tx_limits_parser import SOURCE_FIELD_NAMES as TX_FIELDS
from data_platform.metadata.increment03_seed import _upsert_metric
from data_platform.metadata.increment033_seed import _upsert_mapping
from data_platform.models.canonical import CanonicalPhysicalAsset, CanonicalProduct, ConsumerProduct, IntertieSignConvention, MetricFormula, MetricSettlementCrosswalk
from data_platform.models.lineage import Transformation
from data_platform.models.semantic import SemanticEdge
from data_platform.models.source import Publisher, SourceDataset

B1_METRICS = [
    dict(slug="all_in_service_limit_mw", display_name="All-in-Service Limit",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="publication_vintage",
         native_grain="PUBLICATION_VINTAGE",
         business_definition="Transmission facility all-in-service OperatingLimit as published.",
         technical_definition="InterfaceData/OperatingLimit on TxLimitsAllInService0to34Days",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="outage_limit_mw", display_name="Outage Limit",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="publication_vintage",
         native_grain="PUBLICATION_VINTAGE",
         business_definition="Outage-reduced OperatingLimit as published for D0–2 or D3–34.",
         technical_definition="InterfaceData/OperatingLimit on TxLimitsOutage* reports",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="capacity_reduction_mw", display_name="Capacity Reduction",
         classification=DERIVED, formula="all_in_service_limit_mw - outage_limit_mw", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="publication_vintage",
         business_definition="Capability unavailable because of an outage. Negative values are not clamped.",
         null_rule="NULL if either published limit is missing",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="capacity_reduction_pct", display_name="Capacity Reduction Percent",
         classification=DERIVED, formula="capacity_reduction_mw / all_in_service_limit_mw * 100", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="percent", unit_symbol="%",
         measure_type="ratio", time_grain="publication_vintage",
         zero_denominator_rule="all_in_service_limit_mw = 0 -> NULL",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="remaining_capability_pct", display_name="Remaining Capability Percent",
         classification=DERIVED, formula="outage_limit_mw / all_in_service_limit_mw * 100", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="percent", unit_symbol="%",
         measure_type="ratio", time_grain="publication_vintage",
         zero_denominator_rule="all_in_service_limit_mw = 0 -> NULL",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="limit_revision_mw", display_name="Outage Limit Revision",
         classification=DERIVED, formula="current_published_outage_limit_mw - prior_published_outage_limit_mw",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="publication_vintage",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="scheduled_import_mw", display_name="Scheduled Import",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         business_definition="Intertie Schedule Import as published.",
         technical_definition="Schedules/Schedule/Import",
         canonical_product_slug="intertie_market_interval", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="scheduled_export_mw", display_name="Scheduled Export",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         business_definition="Intertie Schedule Export as published.",
         technical_definition="Schedules/Schedule/Export",
         canonical_product_slug="intertie_market_interval", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="actual_flow_mw", display_name="Actual Intertie Flow",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="5_minute",
         native_grain="5_MINUTE",
         business_definition="Intertie Actual Flow as published. Sign convention UNVERIFIED.",
         technical_definition="Actuals/Actual/Flow",
         canonical_product_slug="intertie_market_interval", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="recomputed_net_schedule_mw", display_name="QA Recomputed Net Schedule",
         classification=DERIVED, formula="scheduled_import_mw - scheduled_export_mw", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="hourly",
         business_definition="QA-only. Does not replace a publisher net schedule.",
         canonical_product_slug="intertie_market_interval", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="schedule_flow_deviation_mw", display_name="Schedule-Flow Deviation",
         classification=DERIVED, formula="actual_flow_mw - net_schedule_mw", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="native",
         business_definition="Blocked for commercial utilization until sign convention is VERIFIED.",
         canonical_product_slug="intertie_market_interval", claim_type="COMPARATIVE",
         certification_status="draft"),
    dict(slug="directional_limit_utilization_pct", display_name="Directional Limit Utilization",
         classification=DERIVED, formula="ABS(actual_flow_mw) / applicable_directional_limit_mw * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="native",
         zero_denominator_rule="applicable_directional_limit_mw = 0 -> NULL",
         comparability_requirement="requires VERIFIED direction contract; no generic-limit shortcut",
         canonical_product_slug="intertie_market_interval", claim_type="COMPARATIVE",
         certification_status="draft"),
    dict(slug="rights_awarded_mw", display_name="TR Rights Awarded",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="auction_round",
         business_definition="TRA post-auction TRMWPurchased.",
         technical_definition="AuctionSalesSummary/TRMWPurchased",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="auction_mcp", display_name="TRA Market Clearing Price",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="dollar", unit_symbol="$", measure_type="price", time_grain="auction_round",
         business_definition="TRA post-auction PurchasedPrice as published.",
         technical_definition="AuctionSalesSummary/PurchasedPrice",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="forecast_ttc_mw", display_name="Forecast TTC",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="auction_round",
         business_definition="TRA pre-auction ExpectedATC. Not realized physical flow.",
         technical_definition="ReportLineItem/ExpectedATC",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="rights_ttc_ratio_pct", display_name="Rights to TTC Ratio",
         classification=DERIVED, formula="rights_awarded_mw / forecast_ttc_mw * 100", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="percent", unit_symbol="%",
         measure_type="ratio", time_grain="auction_round",
         zero_denominator_rule="forecast_ttc_mw = 0 -> NULL",
         comparability_requirement="blocked unless auction period, path, and direction are exactly aligned",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="draft"),
    dict(slug="auction_mcp_change", display_name="LT Round MCP Change",
         classification=DERIVED, formula="round_2_mcp - round_1_mcp", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="dollar", unit_symbol="$",
         measure_type="price", time_grain="auction_round",
         comparability_requirement="same AuctionName and path; LT rounds only",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="st_lt_mcp_spread", display_name="ST-LT MCP Spread",
         classification=DERIVED, formula="st_mcp - lt_mcp", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="dollar", unit_symbol="$",
         measure_type="price", time_grain="auction_round",
         comparability_requirement="blocked across incompatible delivery periods",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="draft"),
    dict(slug="hourly_external_congestion_spread_per_mw", display_name="Hourly External Congestion Spread",
         classification=DERIVED,
         formula="withdrawal_zone_DA_external_congestion_price - injection_zone_DA_external_congestion_price",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="dollar_per_megawatt_hour", unit_symbol="$/MWh", measure_type="price", time_grain="hourly",
         comparability_requirement="blocked until IntertiePLName maps exactly to TRA zones",
         canonical_product_slug="energy_price_location_interval", claim_type="COMPARATIVE",
         certification_status="draft"),
    dict(slug="quantity_kw", display_name="Tariff Peak Quantity kW",
         classification=PUBLISHED, ieso_published=True, methodology_owner="IESO",
         unit="kilowatt", unit_symbol="kW", measure_type="power", time_grain="hourly",
         business_definition="TTDC Quantity(kw) as published. Not Ontario Demand.",
         technical_definition="Quantity(kw)",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="preliminary_system_demand_mw", display_name="Preliminary System Demand",
         classification=DERIVED, formula="preliminary_quantity_kw / 1000", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="hourly",
         business_definition="Unit conversion of published preliminary Quantity(kw).",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="final_system_demand_mw", display_name="Final System Demand",
         classification=DERIVED, formula="final_quantity_kw / 1000", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="hourly",
         business_definition="Unit conversion of published final Quantity(kw).",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="preliminary_to_final_adjustment_mw", display_name="Prelim-to-Final Adjustment",
         classification=DERIVED, formula="final_system_demand_mw - preliminary_system_demand_mw",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="megawatt", unit_symbol="MW", measure_type="power", time_grain="hourly",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="adjustment_pct", display_name="Prelim-to-Final Adjustment Percent",
         classification=DERIVED, formula="adjustment_mw / preliminary_system_demand_mw * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="hourly",
         zero_denominator_rule="preliminary_system_demand_mw = 0 -> NULL",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="final_monthly_peak_mw", display_name="Final Monthly Peak",
         classification=DERIVED, formula="MAX(final_system_demand_mw)", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="monthly", aggregation_type="max",
         canonical_product_slug="transmission_capacity_outage", claim_type="DESCRIPTIVE",
         certification_status="validated"),
    dict(slug="distance_from_monthly_peak_mw", display_name="Distance from Monthly Peak",
         classification=DERIVED, formula="monthly_peak - hourly_final_system_demand", formula_version="1.0.0",
         methodology_owner="Ask Bhalo", ieso_published=False, unit="megawatt", unit_symbol="MW",
         measure_type="power", time_grain="hourly",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
    dict(slug="distance_from_monthly_peak_pct", display_name="Distance from Monthly Peak Percent",
         classification=DERIVED, formula="distance_from_monthly_peak_mw / monthly_peak * 100",
         formula_version="1.0.0", methodology_owner="Ask Bhalo", ieso_published=False,
         unit="percent", unit_symbol="%", measure_type="ratio", time_grain="hourly",
         zero_denominator_rule="monthly_peak = 0 -> NULL",
         canonical_product_slug="transmission_capacity_outage", claim_type="COMPARATIVE",
         certification_status="validated"),
]

B1_FORMULAS = [
    dict(metric_slug="capacity_reduction_mw", classification=DERIVED,
         formula="all_in_service_limit_mw - outage_limit_mw", formula_version="1.0.0",
         input_metrics="all_in_service_limit_mw,outage_limit_mw", unit="MW", grain="PUBLICATION_VINTAGE",
         join_rule="exact InterfaceName; no fuzzy match", methodology_owner="Ask Bhalo",
         sign_semantics="Positive means outage reduced capability versus all-in-service. Negatives are preserved."),
    dict(metric_slug="capacity_reduction_pct", classification=DERIVED,
         formula="capacity_reduction_mw / all_in_service_limit_mw * 100", formula_version="1.0.0",
         input_metrics="capacity_reduction_mw,all_in_service_limit_mw", unit="percent", grain="PUBLICATION_VINTAGE",
         denominator_rule="all_in_service_limit_mw = 0 -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="remaining_capability_pct", classification=DERIVED,
         formula="outage_limit_mw / all_in_service_limit_mw * 100", formula_version="1.0.0",
         input_metrics="outage_limit_mw,all_in_service_limit_mw", unit="percent", grain="PUBLICATION_VINTAGE",
         denominator_rule="all_in_service_limit_mw = 0 -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="limit_revision_mw", classification=DERIVED,
         formula="current_published_outage_limit_mw - prior_published_outage_limit_mw", formula_version="1.0.0",
         input_fields="OperatingLimit", unit="MW", grain="PUBLICATION_VINTAGE",
         join_rule="same interface × start × end × horizon ordered by CreatedAt", methodology_owner="Ask Bhalo"),
    dict(metric_slug="recomputed_net_schedule_mw", classification=DERIVED,
         formula="scheduled_import_mw - scheduled_export_mw", formula_version="1.0.0",
         input_metrics="scheduled_import_mw,scheduled_export_mw", unit="MW", grain="HOURLY",
         methodology_owner="Ask Bhalo", aggregation_rule="QA-only"),
    dict(metric_slug="schedule_flow_deviation_mw", classification=DERIVED,
         formula="actual_flow_mw - net_schedule_mw", formula_version="1.0.0",
         input_metrics="actual_flow_mw,net_schedule_mw", unit="MW", grain="native",
         comparability_requirement="blocked until sign convention VERIFIED", methodology_owner="Ask Bhalo"),
    dict(metric_slug="directional_limit_utilization_pct", classification=DERIVED,
         formula="ABS(actual_flow_mw) / applicable_directional_limit_mw * 100", formula_version="1.0.0",
         input_metrics="actual_flow_mw,applicable_directional_limit_mw", unit="percent", grain="native",
         denominator_rule="zero or missing directional limit -> NULL",
         comparability_requirement="no generic-limit shortcut", methodology_owner="Ask Bhalo"),
    dict(metric_slug="rights_ttc_ratio_pct", classification=DERIVED,
         formula="rights_awarded_mw / forecast_ttc_mw * 100", formula_version="1.0.0",
         input_metrics="rights_awarded_mw,forecast_ttc_mw", unit="percent", grain="AUCTION_ROUND",
         denominator_rule="forecast_ttc_mw = 0 -> NULL",
         join_rule="blocked without exact path/period/direction alignment", methodology_owner="Ask Bhalo"),
    dict(metric_slug="auction_mcp_change", classification=DERIVED,
         formula="round_2_mcp - round_1_mcp", formula_version="1.0.0",
         input_metrics="auction_mcp", unit="$", grain="AUCTION_ROUND",
         join_rule="same AuctionName and InjectionZone/WithdrawalZone", methodology_owner="Ask Bhalo"),
    dict(metric_slug="st_lt_mcp_spread", classification=DERIVED,
         formula="st_mcp - lt_mcp", formula_version="1.0.0",
         input_metrics="auction_mcp", unit="$", grain="AUCTION_ROUND",
         comparability_requirement="incompatible delivery periods -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="hourly_external_congestion_spread_per_mw", classification=DERIVED,
         formula="withdrawal_zone_DA_external_congestion_price - injection_zone_DA_external_congestion_price",
         formula_version="1.0.0", input_fields="LMP where LMPComponent=External Congestion Price",
         unit="$/MWh", grain="HOURLY",
         join_rule="blocked until IntertiePLName maps exactly to TRA zones",
         methodology_owner="Ask Bhalo", sign_semantics="Documented only after zone mapping is certified."),
    dict(metric_slug="preliminary_system_demand_mw", classification=DERIVED,
         formula="preliminary_quantity_kw / 1000", formula_version="1.0.0",
         input_fields="Quantity(kw)", unit="MW", grain="HOURLY", methodology_owner="Ask Bhalo"),
    dict(metric_slug="final_system_demand_mw", classification=DERIVED,
         formula="final_quantity_kw / 1000", formula_version="1.0.0",
         input_fields="Quantity(kw)", unit="MW", grain="HOURLY", methodology_owner="Ask Bhalo"),
    dict(metric_slug="preliminary_to_final_adjustment_mw", classification=DERIVED,
         formula="final_system_demand_mw - preliminary_system_demand_mw", formula_version="1.0.0",
         input_metrics="final_system_demand_mw,preliminary_system_demand_mw", unit="MW", grain="HOURLY",
         methodology_owner="Ask Bhalo"),
    dict(metric_slug="adjustment_pct", classification=DERIVED,
         formula="adjustment_mw / preliminary_system_demand_mw * 100", formula_version="1.0.0",
         input_metrics="preliminary_to_final_adjustment_mw,preliminary_system_demand_mw", unit="percent",
         grain="HOURLY", denominator_rule="preliminary_system_demand_mw = 0 -> NULL", methodology_owner="Ask Bhalo"),
    dict(metric_slug="final_monthly_peak_mw", classification=DERIVED,
         formula="MAX(final_system_demand_mw)", formula_version="1.0.0",
         input_metrics="final_system_demand_mw", unit="MW", grain="MONTHLY",
         aggregation_rule="max of hourly final MW in calendar month", methodology_owner="Ask Bhalo"),
    dict(metric_slug="distance_from_monthly_peak_mw", classification=DERIVED,
         formula="monthly_peak - hourly_final_system_demand", formula_version="1.0.0",
         input_metrics="final_monthly_peak_mw,final_system_demand_mw", unit="MW", grain="HOURLY",
         methodology_owner="Ask Bhalo"),
    dict(metric_slug="distance_from_monthly_peak_pct", classification=DERIVED,
         formula="distance_from_monthly_peak_mw / monthly_peak * 100", formula_version="1.0.0",
         input_metrics="distance_from_monthly_peak_mw,final_monthly_peak_mw", unit="percent", grain="HOURLY",
         denominator_rule="monthly_peak = 0 -> NULL", methodology_owner="Ask Bhalo"),
]

B1_DATASETS = (
    dict(slug="ieso_tx_limits_all_in_service", name="Transmission Facility All in Service Limits Report (Days 0 to 34)",
         description="All-in-service interface OperatingLimit vintages.", topic="transmission",
         source_url="https://reports-public.ieso.ca/public/TxLimitsAllInService0to34Days/",
         public_report_base_url="https://reports-public.ieso.ca/public/TxLimitsAllInService0to34Days/",
         source_format="xml", expected_frequency="daily", identity_key="ieso:dir:TxLimitsAllInService0to34Days",
         canonical_source_name="TxLimitsAllInService0to34Days", data_grain="interface × publication vintage × effective window",
         source_retention_type="ROLLING_PUBLIC_WINDOW"),
    dict(slug="ieso_tx_limits_outage_d0_2", name="Transmission Facility Outage Limits Report (Days 0 to 2)",
         description="Near-term outage-reduced interface limits. Every _vN retained.", topic="transmission",
         source_url="https://reports-public.ieso.ca/public/TxLimitsOutage0to2Days/",
         public_report_base_url="https://reports-public.ieso.ca/public/TxLimitsOutage0to2Days/",
         source_format="xml", expected_frequency="intra_day", identity_key="ieso:dir:TxLimitsOutage0to2Days",
         canonical_source_name="TxLimitsOutage0to2Days", data_grain="interface × publication vintage × outage window",
         source_retention_type="ROLLING_PUBLIC_WINDOW"),
    dict(slug="ieso_tx_limits_outage_d3_34", name="Transmission Facility Outage Limits Report (Days 3 to 34)",
         description="Forward outage-reduced interface limits. Every _vN retained.", topic="transmission",
         source_url="https://reports-public.ieso.ca/public/TxLimitsOutage3to34Days/",
         public_report_base_url="https://reports-public.ieso.ca/public/TxLimitsOutage3to34Days/",
         source_format="xml", expected_frequency="daily", identity_key="ieso:dir:TxLimitsOutage3to34Days",
         canonical_source_name="TxLimitsOutage3to34Days", data_grain="interface × publication vintage × outage window",
         source_retention_type="ROLLING_PUBLIC_WINDOW"),
    dict(slug="ieso_intertie_schedule_flow", name="Intertie Schedule and Flow Report",
         description="Hourly import/export schedules and 5-minute actual flows.", topic="intertie",
         source_url="https://reports-public.ieso.ca/public/IntertieScheduleFlow/",
         public_report_base_url="https://reports-public.ieso.ca/public/IntertieScheduleFlow/",
         source_format="xml", expected_frequency="hourly", identity_key="ieso:dir:IntertieScheduleFlow",
         canonical_source_name="IntertieScheduleFlow", data_grain="intertie × hour / 5-minute interval",
         source_retention_type="ROLLING_PUBLIC_WINDOW"),
    dict(slug="ieso_realtime_intertie_sched_limits", name="Realtime Intertie Scheduling Limits Report",
         description="5-minute intertie scheduling limits by publisher zone name.", topic="intertie",
         source_url="https://reports-public.ieso.ca/public/RealtimeIntertieSchedLimits/",
         public_report_base_url="https://reports-public.ieso.ca/public/RealtimeIntertieSchedLimits/",
         source_format="xml", expected_frequency="5_minute", identity_key="ieso:dir:RealtimeIntertieSchedLimits",
         canonical_source_name="RealtimeIntertieSchedLimits", data_grain="intertie zone × 5-minute interval",
         source_retention_type="ROLLING_PUBLIC_WINDOW"),
    dict(slug="ieso_tra_postauction_mcp_lt_r1", name="TRA Post Auction MCP LT Round 1",
         description="Long-term transmission rights round 1 awarded MW and MCP.", topic="transmission_rights",
         source_url="https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr1/",
         public_report_base_url="https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr1/",
         source_format="xml", expected_frequency="auction", identity_key="ieso:dir:TRAPostauctionMCPLTr1",
         canonical_source_name="TRAPostauctionMCPLTr1", data_grain="path × auction round",
         source_retention_type="AUCTION_ARCHIVE"),
    dict(slug="ieso_tra_postauction_mcp_lt_r2", name="TRA Post Auction MCP LT Round 2",
         description="Long-term transmission rights round 2 awarded MW and MCP.", topic="transmission_rights",
         source_url="https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr2/",
         public_report_base_url="https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr2/",
         source_format="xml", expected_frequency="auction", identity_key="ieso:dir:TRAPostauctionMCPLTr2",
         canonical_source_name="TRAPostauctionMCPLTr2", data_grain="path × auction round",
         source_retention_type="AUCTION_ARCHIVE"),
    dict(slug="ieso_tra_postauction_mcp_st", name="TRA Post Auction MCP ST",
         description="Short-term transmission rights awarded MW and MCP.", topic="transmission_rights",
         source_url="https://reports-public.ieso.ca/public/TRAPostauctionMCPSTr1/",
         public_report_base_url="https://reports-public.ieso.ca/public/TRAPostauctionMCPSTr1/",
         source_format="xml", expected_frequency="auction", identity_key="ieso:dir:TRAPostauctionMCPSTr1",
         canonical_source_name="TRAPostauctionMCPSTr1", data_grain="path × auction round",
         source_retention_type="AUCTION_ARCHIVE"),
    dict(slug="ieso_tra_preauction_ttc_lt", name="Forecast of Transmission Transfer Capability for LT TRA",
         description="LT TRA pre-auction ExpectedATC. Not realized flow.", topic="transmission_rights",
         source_url="https://reports-public.ieso.ca/public/TRAPreauctionTTCLT/",
         public_report_base_url="https://reports-public.ieso.ca/public/TRAPreauctionTTCLT/",
         source_format="xml", expected_frequency="auction", identity_key="ieso:dir:TRAPreauctionTTCLT",
         canonical_source_name="TRAPreauctionTTCLT", data_grain="path × auction vintage",
         source_retention_type="AUCTION_ARCHIVE"),
    dict(slug="ieso_tra_preauction_ttc_st", name="Forecast of Transmission Transfer Capability for ST TRA",
         description="ST TRA pre-auction ExpectedATC. Not realized flow.", topic="transmission_rights",
         source_url="https://reports-public.ieso.ca/public/TRAPreauctionTTCST/",
         public_report_base_url="https://reports-public.ieso.ca/public/TRAPreauctionTTCST/",
         source_format="xml", expected_frequency="auction", identity_key="ieso:dir:TRAPreauctionTTCST",
         canonical_source_name="TRAPreauctionTTCST", data_grain="path × auction vintage",
         source_retention_type="AUCTION_ARCHIVE"),
    dict(slug="ieso_da_hourly_intertie_lmp", name="Day-Ahead Hourly Intertie Energy LMP Report",
         description="DA intertie LMP components including External Congestion Price.", topic="price",
         source_url="https://reports-public.ieso.ca/public/DAHourlyIntertieLMP/",
         public_report_base_url="https://reports-public.ieso.ca/public/DAHourlyIntertieLMP/",
         source_format="xml", expected_frequency="daily", identity_key="ieso:dir:DAHourlyIntertieLMP",
         canonical_source_name="DAHourlyIntertieLMP", data_grain="pricing location × hour × component",
         source_retention_type="ROLLING_PUBLIC_WINDOW"),
    dict(slug="ieso_ttdc_peak_prelim", name="Transmission Tariff Peak System Demand Preliminary",
         description="Preliminary TTDC hourly and peak Quantity(kw).", topic="transmission_tariff",
         source_url="https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Prelim/",
         public_report_base_url="https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Prelim/",
         source_format="html", expected_frequency="monthly", identity_key="ieso:dir:TTDC-PeakSystemDemand-Prelim",
         canonical_source_name="TTDC-PeakSystemDemand-Prelim", data_grain="trading date × hour",
         source_retention_type="MONTHLY_ARCHIVE"),
    dict(slug="ieso_ttdc_peak_final", name="Transmission Tariff Peak System Demand Final",
         description="Final TTDC hourly and peak Quantity(kw).", topic="transmission_tariff",
         source_url="https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Final/",
         public_report_base_url="https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Final/",
         source_format="html", expected_frequency="monthly", identity_key="ieso:dir:TTDC-PeakSystemDemand-Final",
         canonical_source_name="TTDC-PeakSystemDemand-Final", data_grain="trading date × hour",
         source_retention_type="MONTHLY_ARCHIVE"),
)


def seed_increment_034(session: Session) -> None:
    for spec in B1_METRICS:
        validate_metric_spec(spec)
        _upsert_metric(session, spec)
    allowed = {c.key for c in MetricFormula.__table__.columns} - {"id", "created_at", "updated_at"}
    for spec in B1_FORMULAS:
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
    _ensure_b1_datasets(session)
    _upsert_b1_mappings(session)
    _activate_assets(session)
    _update_products(session)
    _seed_graph(session)
    _update_sign_notes(session)
    _seed_ct_crosswalk(session)
    session.flush()


def _ensure_b1_datasets(session: Session) -> None:
    ieso = session.scalar(select(Publisher).where(Publisher.slug == "ieso"))
    if ieso is None:
        return
    for spec in B1_DATASETS:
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


def _upsert_b1_mappings(session: Session) -> None:
    for field, source_field in TX_FIELDS.items():
        _upsert_mapping(
            session, product="transmission_capacity_outage", field=field,
            identity="ieso:dir:TxLimitsOutage0to2Days", source_field=source_field,
            notes="Verified from live TxLimits XML 2026-08-26. Shared schema with all-in-service and D3–34.",
        )
        _upsert_mapping(
            session, product="transmission_capacity_outage", field=field,
            identity="ieso:dir:TxLimitsAllInService0to34Days", source_field=source_field,
            notes="Verified from live TxLimitsAllInService XML 2026-08-26.",
        )
        _upsert_mapping(
            session, product="transmission_capacity_outage", field=field,
            identity="ieso:dir:TxLimitsOutage3to34Days", source_field=source_field,
            notes="Verified from live TxLimitsOutage3to34Days XML 2026-08-26.",
        )
    for field, source_field in ISF_FIELDS.items():
        _upsert_mapping(
            session, product="intertie_market_interval", field=field,
            identity="ieso:dir:IntertieScheduleFlow", source_field=source_field,
            notes="Verified from live IntertieScheduleFlow XML 2026-08-26. Sign convention remains UNVERIFIED.",
        )
    for field, source_field in TRA_SOURCE_FIELDS.items():
        _upsert_mapping(
            session, product="transmission_capacity_outage", field=field,
            identity="ieso:dir:TRAPostauctionMCPLTr1", source_field=source_field,
            notes="Verified from live TRA post-auction XML. Same schema for LT r2 and ST.",
        )
    for field, source_field in TTC_SOURCE_FIELDS.items():
        _upsert_mapping(
            session, product="transmission_capacity_outage", field=field,
            identity="ieso:dir:TRAPreauctionTTCLT", source_field=source_field,
            notes="Verified from live TRA pre-auction TTC XML. forecast_ttc_mw maps to ExpectedATC.",
        )
    for field, source_field in LMP_SOURCE_FIELDS.items():
        _upsert_mapping(
            session, product="energy_price_location_interval", field=field,
            identity="ieso:dir:DAHourlyIntertieLMP", source_field=source_field,
            notes="Verified from live DAHourlyIntertieLMP XML. External Congestion Price is a LMPComponent.",
        )
    for field, source_field in TTDC_FIELDS.items():
        _upsert_mapping(
            session, product="transmission_capacity_outage", field=field,
            identity="ieso:dir:TTDC-PeakSystemDemand-Prelim", source_field=source_field,
            notes="Verified from live TTDC HTML. Quantity is kW, not Ontario Demand.",
        )


def _activate_assets(session: Session) -> None:
    tables = {
        "transmission_all_in_service_limits": ("std_ieso_tx_limit_interface", "All-in-service OperatingLimit vintages."),
        "transmission_outage_limits_d0_2": ("std_ieso_tx_limit_interface", "D0–2 outage OperatingLimit vintages."),
        "transmission_outage_limits_d3_34": ("std_ieso_tx_limit_interface", "D3–34 outage OperatingLimit vintages."),
        "transmission_tariff_peak": ("cur_transmission_tariff_peak_hourly", "TTDC prelim/final hourly MW."),
        "tra_ttc_forecast": ("std_ieso_tra_ttc", "TRA pre-auction ExpectedATC."),
        "intertie_schedule_hourly": ("std_ieso_intertie_schedule_hourly", "Hourly import/export schedules."),
        "intertie_flow_limit_5min": ("std_ieso_intertie_flow_5min", "Five-minute actual flows; limits stored separately."),
    }
    for slug, (table, notes) in tables.items():
        asset = session.scalar(select(CanonicalPhysicalAsset).where(CanonicalPhysicalAsset.slug == slug))
        if asset is not None:
            asset.physical_table = table
            asset.lifecycle = "ACTIVE"
            asset.notes = notes
    for code, status in (("C08", "DATA_BUILDING"), ("C09", "DATA_BUILDING")):
        product = session.scalar(select(CanonicalProduct).where(CanonicalProduct.code == code))
        if product is not None and product.status not in {"BETA", "PUBLISHED"}:
            product.status = status


def _update_products(session: Session) -> None:
    updates = {
        27: dict(
            published_metrics="scheduled_import_mw,scheduled_export_mw,actual_flow_mw",
            derived_metrics="recomputed_net_schedule_mw,schedule_flow_deviation_mw,directional_limit_utilization_pct",
        ),
        28: dict(
            published_metrics="all_in_service_limit_mw,outage_limit_mw",
            derived_metrics="capacity_reduction_mw,capacity_reduction_pct,remaining_capability_pct,limit_revision_mw",
        ),
        29: dict(
            published_metrics="rights_awarded_mw,auction_mcp,forecast_ttc_mw",
            derived_metrics="rights_ttc_ratio_pct,auction_mcp_change,st_lt_mcp_spread,hourly_external_congestion_spread_per_mw",
        ),
        30: dict(
            published_metrics="quantity_kw",
            derived_metrics="preliminary_system_demand_mw,final_system_demand_mw,preliminary_to_final_adjustment_mw,adjustment_pct,final_monthly_peak_mw,distance_from_monthly_peak_mw,distance_from_monthly_peak_pct",
        ),
    }
    for code, payload in updates.items():
        product = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_code == code))
        if product is None:
            continue
        product.published_metrics = payload["published_metrics"]
        product.derived_metrics = payload["derived_metrics"]
        if product.lifecycle not in {"BETA", "LIVE"}:
            product.lifecycle = "DATA_BUILDING"
            product.delivery_status = "IN_BUILD"
            product.status = "DATA_BUILDING"


def _seed_graph(session: Session) -> None:
    edges = [
        ("canonical_product", "C08", "PRODUCT_USES_CANONICAL_PRODUCT", "consumer_product", "energy.ontario.intertie_schedule_flow_limit_utilization"),
        ("canonical_product", "C09", "PRODUCT_USES_CANONICAL_PRODUCT", "consumer_product", "energy.ontario.transmission_outage_capacity_impact"),
        ("canonical_product", "C09", "PRODUCT_USES_CANONICAL_PRODUCT", "consumer_product", "energy.ontario.transmission_rights_auction_and_congestion_value"),
        ("canonical_product", "C09", "PRODUCT_USES_CANONICAL_PRODUCT", "consumer_product", "energy.ontario.transmission_peak_and_network_charge_intelligence"),
        ("metric", "capacity_reduction_mw", "METRIC_DERIVED_FROM", "metric", "all_in_service_limit_mw"),
        ("metric", "capacity_reduction_mw", "METRIC_DERIVED_FROM", "metric", "outage_limit_mw"),
        ("source_dataset", "ieso:dir:IntertieScheduleFlow", "INTERTIE_HAS_SCHEDULE", "canonical_product", "C08"),
        ("source_dataset", "ieso:dir:IntertieScheduleFlow", "INTERTIE_HAS_FLOW", "canonical_product", "C08"),
        ("source_dataset", "ieso:dir:RealtimeIntertieSchedLimits", "INTERTIE_HAS_LIMIT", "canonical_product", "C08"),
        ("source_dataset", "ieso:dir:TxLimitsAllInService0to34Days", "INTERFACE_HAS_BASE_LIMIT", "canonical_product", "C09"),
        ("source_dataset", "ieso:dir:TxLimitsOutage0to2Days", "INTERFACE_HAS_OUTAGE_LIMIT", "canonical_product", "C09"),
        ("source_dataset", "ieso:dir:TRAPostauctionMCPLTr1", "TR_PATH_HAS_AUCTION", "canonical_product", "C09"),
        ("source_dataset", "ieso:dir:TRAPreauctionTTCLT", "TR_AUCTION_HAS_TTC", "canonical_product", "C09"),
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
                    provenance="Increment 03.4 live IESO source verification",
                )
            )


def _update_sign_notes(session: Session) -> None:
    sign = session.scalar(select(IntertieSignConvention).limit(1))
    if sign is None or sign.verification_status == "VERIFIED":
        return
    sign.notes = (
        "Live Intertie Schedule and Flow XML publishes Import and Export separately and Flow as a signed Actual. "
        "IntertieScheduleFlow_h2.pdf returned HTTP 404 on 2026-08-26. Do not infer positive_flow_meaning from samples. "
        "RT scheduling-limit zones use IN/IX suffixes and are not auto-matched to schedule names."
    )
    sign.verification_status = "UNVERIFIED"
    spec = dict(
        id="intertie_sign_convention_gate",
        name="Intertie sign convention gate",
        description="Product 27 utilization stays blocked until publisher documents positive/negative flow meaning.",
        version="1.0.0",
        code_reference="data_platform/ingestion/sources/ieso/intertie_schedule_flow_parser.py",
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


def _seed_ct_crosswalk(session: Session) -> None:
    for metric_slug, charge, name, rel, missing in (
        ("auction_mcp", "104", "Transmission Rights Settlement", "DIRECT_INPUT", "holding-specific TR quantity/position"),
        ("final_system_demand_mw", "650", "Network Charge", "CONTEXT", "customer-specific metered billing-demand"),
    ):
        row = session.scalar(
            select(MetricSettlementCrosswalk).where(
                MetricSettlementCrosswalk.metric_slug == metric_slug,
                MetricSettlementCrosswalk.charge_type == charge,
            )
        )
        payload = dict(
            metric_slug=metric_slug,
            canonical_product="transmission_capacity_outage",
            charge_type=charge,
            charge_type_name=name,
            source_document="IESO Charge Types and Equations",
            relationship_type=rel,
            equation_classification=PUBLISHED if charge == "650" else PUBLISHED,
            public_reproducibility="PARTIALLY_REPRODUCIBLE",
            missing_public_inputs=missing,
            settlement_claim_allowed=False,
            methodology_version="1.0.0",
            settlement_resolution="SETTLEMENT_LINKED",
        )
        if row is None:
            session.add(MetricSettlementCrosswalk(**payload))
        else:
            row.settlement_claim_allowed = False
            row.missing_public_inputs = missing
            row.relationship_type = rel
