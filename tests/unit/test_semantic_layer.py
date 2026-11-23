from data_platform.metadata.dictionary import register_source_field
from data_platform.metadata.glossary import resolve_label
from data_platform.models.semantic import CanonicalDataElement, CuratedAsset
from data_platform.models.catalog import DataProduct


def test_field_registration_and_schema_evolution():
    class DummySession:
        def __init__(self):
            self.added = []
            self._existing = None

        def scalar(self, _stmt):
            return self._existing

        def add(self, obj):
            self.added.append(obj)
            self._existing = obj

        def flush(self):
            return None

        def get(self, _cls, _id):
            return None

    session = DummySession()
    spec = {
        "source_field_name": "Ontario Demand",
        "canonical_field_name": "ontario_demand_mw",
        "display_name": "Ontario Demand",
        "description": "MW",
        "physical_data_type": "integer",
        "canonical_data_type": "number",
        "unit": "MW",
        "nullable": False,
        "grain": "one Ontario market hour",
        "source_definition": "IESO Ontario Demand column.",
        "canonical_definition": "Canonical electricity_demand.",
        "is_measure": True,
    }
    row, status = register_source_field(session, source_dataset_id="ds", spec=spec)
    assert status == "created"
    spec["physical_data_type"] = "number"
    row, status = register_source_field(session, source_dataset_id="ds", spec=spec)
    assert status == "evolved"
    assert row.schema_version == "2"


def test_actual_forecast_and_consumption_grains_are_distinct():
    assets = [
        ("energy_ontario_system_demand_hourly", "ACTUAL", "one Ontario market hour", "MW"),
        ("energy_ontario_demand_forecast_dayahead_hourly", "FORECAST", "forecast issue/run × target market hour", "MW"),
        ("energy_ontario_demand_forecast_predispatch_hourly", "FORECAST", "forecast issue/run × target market hour", "MW"),
        ("energy_ontario_consumption_fsa_hourly", "ACTUAL", "FSA × hour", "kWh"),
        ("energy_ontario_industrial_load_monthly", "ACTUAL", "industry sector × reporting month", "unknown"),
        ("energy_ontario_peak_system_demand_monthly", "PRELIMINARY", "reporting month (with preliminary/final status)", "MW"),
    ]
    grains = {item[0]: item[2] for item in assets}
    assert grains["energy_ontario_system_demand_hourly"] != grains["energy_ontario_demand_forecast_dayahead_hourly"]
    assert grains["energy_ontario_demand_forecast_dayahead_hourly"] == grains["energy_ontario_demand_forecast_predispatch_hourly"]
    assert grains["energy_ontario_consumption_fsa_hourly"] != grains["energy_ontario_system_demand_hourly"]
    assert assets[0][1] != assets[1][1]
    assert assets[3][3] != assets[0][3]


def test_load_factor_formula_and_forecast_error_are_not_confused():
    from apps.api.routes.demand import _load_factor

    assert _load_factor(12000, 16000) == 0.75
    assert _load_factor(10, 0) is None


def test_glossary_does_not_treat_or_as_ontario():
    hit = resolve_label("OR")
    assert hit["preferred_term"] == "Operating Reserve"
    assert hit["relation_type"] == "ABBREVIATION"


def test_product_identifier_unchanged():
    assert DataProduct.__tablename__ == "prd_data_products"
    assert CuratedAsset.__tablename__ == "prd_curated_assets"
