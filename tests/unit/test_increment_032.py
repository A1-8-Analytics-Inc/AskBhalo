from data_platform.canonical.demand_actual import forecast_improvement_mw
from data_platform.governance.classifications import (
    DERIVED,
    IESO_EQUATION,
    MODELLED,
    PUBLISHED,
    ClassificationError,
    hourly_average,
    mw_intervals_to_mwh,
    validate_metric_spec,
    zero_denominator_to_null,
)
from data_platform.governance.prohibited import (
    blocks_ontario_demand_forecast_error,
    capability_metrics_applicable,
    source_blank_must_not_become_zero,
    vg_forecast_metrics_applicable,
)
from data_platform.metadata.increment032.contracts import CANONICAL_PRODUCTS
from data_platform.metadata.increment032.products import CONSUMER_PRODUCTS


def test_canonical_names_are_not_xml_paths():
    for product in CANONICAL_PRODUCTS:
        for field in product["fields"]:
            name = field["canonical_field"]
            assert ":" not in name
            assert "<" not in name
            assert name == name.lower().replace("-", "_") or "_" in name or name.isidentifier()
            assert name == field["technical_name"]


def test_unverified_source_fields_are_not_marked_verified():
    for product in CANONICAL_PRODUCTS:
        for mapping in product.get("mappings", []):
            if mapping["verification_status"] == "VERIFIED":
                assert mapping.get("source_field_name")
            if not mapping.get("source_field_name"):
                assert mapping["verification_status"] in {"REPORT_CONCEPT_ONLY", "UNVERIFIED", "NOT_APPLICABLE"}


def test_native_grains_not_flattened():
    c05 = next(row for row in CANONICAL_PRODUCTS if row["slug"] == "energy_price_location_interval")
    grains = {asset["native_grain"] for asset in c05["assets"]}
    assert grains == {"HOURLY", "5_MINUTE"}
    c01 = next(row for row in CANONICAL_PRODUCTS if row["slug"] == "demand_forecast_actual_hourly")
    assert {asset["slug"] for asset in c01["assets"]} == {"demand_forecast_hourly_vintage", "demand_actual_hourly"}
    assert c01["assets"][0]["vintage_in_business_key"] is True
    assert c01["assets"][1]["vintage_in_business_key"] is False


def test_classification_rules():
    validate_metric_spec({"classification": PUBLISHED, "ieso_published": True, "methodology_owner": "IESO"})
    try:
        validate_metric_spec({"classification": PUBLISHED, "ieso_published": False, "formula": "x-y", "methodology_owner": "Ask Bhalo", "formula_version": "1"})
        raise AssertionError("expected ClassificationError")
    except ClassificationError:
        pass
    validate_metric_spec({"classification": IESO_EQUATION, "ieso_settlement_equation": True, "equation_reference": "CT104"})
    validate_metric_spec({"classification": DERIVED, "formula": "a-b", "formula_version": "1.0.0"})
    try:
        validate_metric_spec({"classification": DERIVED, "formula": "a-b"})
        raise AssertionError("expected ClassificationError")
    except ClassificationError:
        pass
    try:
        validate_metric_spec({"classification": MODELLED, "certification_status": "published"})
        raise AssertionError("expected ClassificationError")
    except ClassificationError:
        pass


def test_total_load_cannot_be_ontario_demand_forecast_error():
    assert blocks_ontario_demand_forecast_error("ieso_day_ahead_total_load", "ontario_electricity_demand")
    assert blocks_ontario_demand_forecast_error("ieso_predispatch_total_load", "ieso_realtime_ontario_demand")
    assert not blocks_ontario_demand_forecast_error("forecast_average_demand_mw", "actual_average_demand_mw")


def test_forecast_improvement_sign():
    assert forecast_improvement_mw(18000, 17100, 17000) > 0
    assert forecast_improvement_mw(17000, 18000, 17000) < 0


def test_units_and_price_average_and_zero_denominator():
    assert mw_intervals_to_mwh([120] * 12) == 120.0
    assert hourly_average([10, 20, 30]) == 20
    assert zero_denominator_to_null(5, 0) is None
    assert zero_denominator_to_null(5, 2) == 2.5
    kwh_to_mwh = 3500 / 1000
    assert kwh_to_mwh == 3.5


def test_capability_and_vg_population_rules():
    assert capability_metrics_applicable("gas")
    assert not capability_metrics_applicable("wind")
    assert vg_forecast_metrics_applicable("solar")
    assert not vg_forecast_metrics_applicable("nuclear")
    assert source_blank_must_not_become_zero("BLANK", None)
    assert not source_blank_must_not_become_zero("BLANK", 0)


def test_rt_hourly_price_is_derived():
    c05 = next(row for row in CANONICAL_PRODUCTS if row["slug"] == "energy_price_location_interval")
    price = next(field for field in c05["fields"] if field["canonical_field"] == "rt_hourly_average_price")
    assert price["metric_classification"] == DERIVED
    shortfall = next(
        field
        for field in next(row for row in CANONICAL_PRODUCTS if row["slug"] == "operating_reserve_interval")["fields"]
        if field["canonical_field"] == "shortfall_mw"
    )
    assert shortfall["metric_classification"] == PUBLISHED


def test_intertie_utilization_blocked_without_sign():
    c08 = next(row for row in CANONICAL_PRODUCTS if row["slug"] == "intertie_market_interval")
    util = next(field for field in c08["fields"] if field["canonical_field"] == "directional_limit_utilization_pct")
    assert "verified" in (util.get("comparability_requirement") or "").lower()


def test_thirty_consumer_products_commercially_visible():
    assert len(CONSUMER_PRODUCTS) == 30
    assert all(row["commercial_visible"] is True for row in CONSUMER_PRODUCTS)
    assert all(row["commercial_exposed"] is True for row in CONSUMER_PRODUCTS)
    assert all(row["data_available"] is False for row in CONSUMER_PRODUCTS)
    assert all(row["api_available"] is False for row in CONSUMER_PRODUCTS)
    assert all(row["download_available"] is False for row in CONSUMER_PRODUCTS)
    assert all(row["lifecycle"] == "DATA_CONTRACTED" for row in CONSUMER_PRODUCTS)
    assert all(row["lifecycle"] != "LIVE" for row in CONSUMER_PRODUCTS)
    assert all(row["status"] != "PUBLISHED" for row in CONSUMER_PRODUCTS)
    assert all(row["status"] != "LIVE" for row in CONSUMER_PRODUCTS)
    assert {row["product_code"] for row in CONSUMER_PRODUCTS} == set(range(1, 31))
    blocked = [row for row in CONSUMER_PRODUCTS if row["status"] == "BLOCKED"]
    assert blocked
    assert all(row["delivery_status"] == "WAITING_ON_SOURCE" for row in blocked)


def test_no_modelled_metrics_in_contracts():
    for product in CANONICAL_PRODUCTS:
        for field in product["fields"]:
            assert field.get("metric_classification") != MODELLED
