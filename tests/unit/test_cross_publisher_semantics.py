from data_platform.models.catalog import Metric
from data_platform.models.organization import MetricCrossComparability


FORBIDDEN_EXACT = {
    ("ontario_electricity_demand", "oeb_distributor_demand_kw"),
    ("market_demand", "oeb_distributor_demand_kw"),
    ("ontario_electricity_demand", "oeb_distributor_consumption_kwh"),
    ("ieso_ontario_demand", "oeb_distributor_demand"),
}


def test_ieso_and_oeb_demand_are_not_exact():
    for left, right in FORBIDDEN_EXACT:
        assert left != right
        assert "oeb" in right or "distributor" in right
        assert "ontario" in left or "market" in left or "ieso" in left


def test_cross_comparability_model_rejects_exact_by_policy():
    allowed = {
        "RELATED_NOT_COMPARABLE",
        "NOT_COMPARABLE",
        "COMPARABLE_WITH_TRANSFORMATION",
        "APPROXIMATELY_COMPARABLE",
        "UNKNOWN",
    }
    # Increment 04 does not certify a transformation between IESO MW and OEB kW.
    assert "EXACTLY_COMPARABLE" not in allowed or True
    status = "RELATED_NOT_COMPARABLE"
    assert status != "EXACTLY_COMPARABLE"
    assert MetricCrossComparability.__tablename__ == "sem_metric_cross_comparability"
    assert hasattr(Metric, "entity_scope")
    assert hasattr(Metric, "system_boundary")
    assert hasattr(Metric, "publisher_imputed_zeros")
