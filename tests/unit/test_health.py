from data_platform.quality.health import (
    apply_role_impact,
    compose_product_health,
    operational_criticality,
    pipeline_health_from_ingestion,
)


def test_expected_partial_does_not_degrade_product():
    status = compose_product_health(
        composition_partial=True,
        operational="healthy",
        expected_partial_only=True,
    )
    assert status == "healthy"


def test_planned_assets_do_not_make_product_partial():
    status = compose_product_health(composition_partial=True, operational="healthy", expected_partial_only=False)
    assert status == "healthy"
    assert status != "partial"


def test_primary_failure_fails_product():
    assert apply_role_impact("failed", "critical") == "failed"
    status = compose_product_health(composition_partial=True, operational="failed", expected_partial_only=False)
    assert status == "failed"


def test_supporting_failure_does_not_fail_product():
    assert apply_role_impact("failed", "supporting") == "healthy"
    status = compose_product_health(composition_partial=True, operational="healthy", expected_partial_only=False)
    assert status == "healthy"


def test_optional_and_historical_catalogued_are_non_critical():
    assert operational_criticality("OPTIONAL", "catalogued") == "supporting"
    assert operational_criticality("HISTORICAL", "catalogued") == "historical"
    assert operational_criticality("HISTORICAL", "productized") == "critical"
    assert operational_criticality("PRIMARY", "ingestion_ready") == "critical"
    assert apply_role_impact("failed", "historical") == "healthy"
    assert apply_role_impact("degraded", "supporting") == "healthy"


def test_planned_primary_does_not_affect_health():
    assert (
        operational_criticality(
            "PRIMARY",
            "ingestion_ready",
            lifecycle="PLANNED",
            required_for_current_release=False,
        )
        == "planned"
    )
    assert apply_role_impact("failed", "planned") == "healthy"


def test_metric_critical_upstream_degraded_still_calculable():
    assert apply_role_impact("degraded", "critical") == "degraded"


def test_supporting_productized_is_not_critical():
    assert operational_criticality("SUPPORTING", "productized") == "supporting"
    assert apply_role_impact("failed", "supporting") == "healthy"
    assert apply_role_impact("degraded", "supporting") == "healthy"


def test_ephemeral_completed_ingestion_is_healthy():
    class _Ingestion:
        status = "completed"

    assert pipeline_health_from_ingestion(_Ingestion()) == "healthy"
