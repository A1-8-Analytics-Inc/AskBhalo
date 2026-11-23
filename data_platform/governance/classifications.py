"""First-class metric classifications for Increment 03.2.

[P]/[E]/[D]/[M] classify business measures. Dimension canonicalization is not [D].
"""

from __future__ import annotations

PUBLISHED = "PUBLISHED"
IESO_EQUATION = "IESO_EQUATION"
DERIVED = "DERIVED"
MODELLED = "MODELLED"

CLASSIFICATIONS = (PUBLISHED, IESO_EQUATION, DERIVED, MODELLED)

FIELD_ROLES = (
    "IDENTIFIER",
    "DIMENSION",
    "MEASURE",
    "TIMESTAMP",
    "QUALITY",
    "PROVENANCE",
    "SYSTEM_METADATA",
)

VALUE_ORIGINS = (
    "PUBLISHER",
    "CANONICALIZED",
    "ASK_BHALO_DERIVED",
    "IESO_EQUATION",
    "MODELLED",
    "SYSTEM_GENERATED",
)

VERIFICATION_STATUSES = ("VERIFIED", "REPORT_CONCEPT_ONLY", "UNVERIFIED", "NOT_APPLICABLE")

REPRODUCIBILITY = (
    "PUBLICLY_REPRODUCIBLE",
    "PUBLICLY_REPRODUCIBLE_WITH_TRANSFORMATION",
    "PARTIALLY_REPRODUCIBLE",
    "NOT_PUBLICLY_REPRODUCIBLE",
    "FULLY_REPRODUCIBLE",
    "REFERENCE_ONLY",
)

EQUATION_REPRODUCIBILITY = (
    "FULLY_REPRODUCIBLE",
    "PARTIALLY_REPRODUCIBLE",
    "NOT_PUBLICLY_REPRODUCIBLE",
    "REFERENCE_ONLY",
)

PRODUCT_STATUSES = (
    "DISCOVERY",
    "DATA_CONTRACTED",
    "DATA_READY",
    "METRICS_VALIDATING",
    "BETA",
    "PUBLISHED",
    "BLOCKED",
    "DEPRECATED",
)

CLAIM_TYPES = ("DESCRIPTIVE", "COMPARATIVE", "SETTLEMENT_LINKED", "CAUSAL", "PREDICTIVE")

NATIVE_GRAINS = (
    "5_MINUTE",
    "HOURLY",
    "DAILY",
    "MONTHLY",
    "QUARTERLY",
    "YEARLY",
    "FORECAST_VINTAGE",
    "PUBLICATION_VINTAGE",
    "AUCTION_ROUND",
    "EVENT",
)

SOURCE_VALUE_STATUSES = (
    "OBSERVED",
    "BLANK",
    "SUPPRESSED_OR_NOT_PUBLISHED",
    "MISSING_FILE",
    "SOURCE_NA",
    "UNKNOWN",
)

METRIC_QUALITY_FLAGS = ("VALID", "SOURCE_NA", "TELEMETRY_ISSUE", "NOT_APPLICABLE", "INCOMPLETE", "UNKNOWN")

RESERVE_CLASSES = ("10S", "10N", "30R")

FUEL_CAPABILITY_APPLICABLE = ("nuclear", "hydro", "gas", "biofuel")
FUEL_VG_FORECAST_APPLICABLE = ("wind", "solar")


class ClassificationError(ValueError):
    pass


def validate_metric_spec(spec: dict) -> None:
    classification = spec.get("classification")
    if classification not in CLASSIFICATIONS:
        raise ClassificationError(f"Unknown classification: {classification}")
    if classification == PUBLISHED:
        if spec.get("methodology_owner") == "Ask Bhalo" and spec.get("formula") and spec.get("ieso_published") is False:
            raise ClassificationError("[P] cannot contain an Ask Bhalo-authored formula")
        if spec.get("formula_version") and spec.get("ieso_published") is not True:
            raise ClassificationError("[P] must not carry an Ask Bhalo formula_version")
    if classification == IESO_EQUATION and not spec.get("equation_reference") and not spec.get("ieso_settlement_equation"):
        raise ClassificationError("[E] requires an authoritative equation reference")
    if classification == DERIVED:
        if not spec.get("formula") or not spec.get("formula_version"):
            raise ClassificationError("[D] requires formula and formula_version")
        spec.setdefault("methodology_owner", "Ask Bhalo")
    if classification == MODELLED and spec.get("certification_status") in {"validated", "certified", "published"}:
        raise ClassificationError("[M] cannot publish without model metadata; Increment 03.2 publishes none")


def zero_denominator_to_null(numerator, denominator):
    if denominator in (None, 0, 0.0):
        return None
    return numerator / denominator


def mw_intervals_to_mwh(values_mw: list[float], interval_minutes: int = 5) -> float:
    hours = interval_minutes / 60.0
    return sum(float(v) * hours for v in values_mw)


def hourly_average(values: list[float]) -> float | None:
    valid = [float(v) for v in values if v is not None]
    if not valid:
        return None
    return sum(valid) / len(valid)
